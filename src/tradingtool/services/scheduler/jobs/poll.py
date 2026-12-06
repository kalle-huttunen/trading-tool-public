"""poll_open_orders_job — broker fills → fills table + positions + order status.

Runs every 30s during market hours. Idempotent via (order_id, filled_at)
dedup. The cursor (since-timestamp) lives in the data: MAX(filled_at) per
mode.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Literal

from sqlalchemy import func as _func
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from tradingtool.clients.brokers.base import BaseBroker, BrokerFill
from tradingtool.db import get_session
from tradingtool.models import Fill as _FillRow
from tradingtool.models import Order as _OrderRow
from tradingtool.models import Position as _PositionRow
from tradingtool.services import cash_ledger_service as _cash_ledger
from tradingtool.settings import Settings, get_settings

logger = logging.getLogger(__name__)


BrokerFactory = Callable[[Literal["paper", "live"]], BaseBroker]
_DEFAULT_LOOKBACK = timedelta(hours=24)


async def resolve_active_modes(*, session: AsyncSession) -> tuple[Literal["paper", "live"], ...]:
    """Distinct modes present in the strategies table.

    Returns a deterministic ordering (paper before live) so the poll
    iterates predictably."""
    from tradingtool.models import Strategy as _StrategyRow

    stmt = select(_StrategyRow.mode).distinct()
    modes = {row[0] for row in (await session.execute(stmt)).all()}
    ordered: list[Literal["paper", "live"]] = []
    for m in ("paper", "live"):
        if m in modes:
            ordered.append(m)
    return tuple(ordered)


async def poll_open_orders_job(
    *,
    session: AsyncSession | None = None,
    broker_factory: BrokerFactory | None = None,
    settings: Settings | None = None,
) -> int:
    """Reconcile broker fills for every active mode. Returns total fills inserted."""
    s = settings or get_settings()
    if session is not None:
        return await _run(
            session=session,
            broker_factory=broker_factory or _default_broker_factory(s),
        )
    async with get_session() as new_session:
        n = await _run(
            session=new_session,
            broker_factory=broker_factory or _default_broker_factory(s),
        )
        await new_session.commit()
        return n


async def _run(
    *,
    session: AsyncSession,
    broker_factory: BrokerFactory,
) -> int:
    modes = await resolve_active_modes(session=session)
    total_inserted = 0
    for mode in modes:
        n = await _poll_mode(session=session, broker_factory=broker_factory, mode=mode)
        total_inserted += n
    if total_inserted > 0:
        from tradingtool.services import realtime_bus as _rb

        await _rb.publish(session, "fills_polled")
    return total_inserted


async def _poll_mode(
    *,
    session: AsyncSession,
    broker_factory: BrokerFactory,
    mode: Literal["paper", "live"],
) -> int:
    since = await _resolve_cursor(session=session, mode=mode)
    broker = broker_factory(mode)
    try:
        broker_fills = await broker.get_fills_since(since)
    finally:
        await broker.close()
    inserted = 0
    for bf in broker_fills:
        applied = await _apply_fill(session=session, broker_fill=bf, mode=mode)
        if applied:
            inserted += 1
    logger.info(
        "poll_open_orders_ok mode=%s since=%s fills_returned=%d inserted=%d",
        mode,
        since.isoformat(),
        len(broker_fills),
        inserted,
    )
    return inserted


async def _resolve_cursor(
    *,
    session: AsyncSession,
    mode: Literal["paper", "live"],
) -> datetime:
    """MAX(filled_at) from fills joined to orders matching mode, or default."""
    stmt = (
        select(_FillRow.filled_at)
        .join(_OrderRow, _OrderRow.id == _FillRow.order_id)
        .where(_OrderRow.mode == mode)
        .order_by(_FillRow.filled_at.desc())
        .limit(1)
    )
    row = (await session.execute(stmt)).first()
    if row is None:
        return datetime.now(UTC) - _DEFAULT_LOOKBACK
    result: datetime = row[0]
    return result


async def _apply_fill(
    *,
    session: AsyncSession,
    broker_fill: BrokerFill,
    mode: Literal["paper", "live"],
) -> bool:
    """Insert fill, update position, update order status. Returns True if inserted."""
    order_stmt = (
        select(_OrderRow)
        .where(_OrderRow.broker_order_id == broker_fill.broker_order_id)
        .where(_OrderRow.mode == mode)
    )
    order = (await session.execute(order_stmt)).scalar_one_or_none()
    if order is None:
        logger.warning(
            "poll_skip_unknown_broker_order_id broker_order_id=%s mode=%s",
            broker_fill.broker_order_id,
            mode,
        )
        return False

    # Authoritative dedup on broker_fill_id (Plan 15 migration 0002);
    # fall back to (order_id, filled_at) when the broker didn't supply
    # a stable id (e.g., legacy rows).
    if broker_fill.broker_fill_id:
        existing_stmt = select(_FillRow).where(
            _FillRow.broker_fill_id == broker_fill.broker_fill_id
        )
    else:
        existing_stmt = (
            select(_FillRow)
            .where(_FillRow.order_id == order.id)
            .where(_FillRow.filled_at == broker_fill.filled_at)
        )
    if (await session.execute(existing_stmt)).first() is not None:
        return False

    fill_row = _FillRow(
        order_id=order.id,
        qty=broker_fill.qty,
        price=broker_fill.price,
        fee=broker_fill.fee,
        currency=broker_fill.currency,
        filled_at=broker_fill.filled_at,
        broker_fill_id=broker_fill.broker_fill_id or None,
    )
    session.add(fill_row)
    await session.flush()

    await _cash_ledger.apply_fill_to_cash(
        session,
        strategy_name=order.strategy_name,
        side=broker_fill.side,
        qty=broker_fill.qty,
        price=broker_fill.price,
        fee=broker_fill.fee,
    )

    await _update_position(
        session=session,
        strategy_name=order.strategy_name,
        market_code=order.market_code,
        mode=mode,
        ticker=broker_fill.ticker,
        side=broker_fill.side,
        qty=broker_fill.qty,
        price=broker_fill.price,
    )
    await _update_order_status_from_fills(session=session, order=order)
    return True


async def _update_position(
    *,
    session: AsyncSession,
    strategy_name: str,
    market_code: str,
    mode: Literal["paper", "live"],
    ticker: str,
    side: Literal["buy", "sell"],
    qty: Decimal,
    price: Decimal,
) -> None:
    pos_stmt = (
        select(_PositionRow)
        .where(_PositionRow.strategy_name == strategy_name)
        .where(_PositionRow.market_code == market_code)
        .where(_PositionRow.mode == mode)
        .where(_PositionRow.ticker == ticker)
    )
    pos = (await session.execute(pos_stmt)).scalar_one_or_none()
    if pos is None:
        new_qty = qty if side == "buy" else -qty
        session.add(
            _PositionRow(
                strategy_name=strategy_name,
                market_code=market_code,
                mode=mode,
                ticker=ticker,
                qty=new_qty,
                avg_cost=price,
                last_price=price,
                market_value=new_qty * price,
                currency="USD",
            )
        )
        return
    if side == "buy":
        if pos.qty >= 0:
            total_qty = pos.qty + qty
            if total_qty > 0:
                pos.avg_cost = (pos.qty * pos.avg_cost + qty * price) / total_qty
            pos.qty = total_qty
        else:
            pos.qty = pos.qty + qty
            if pos.qty > 0:
                pos.avg_cost = price
    else:  # sell
        if pos.qty > 0:
            pos.qty = pos.qty - qty
        else:
            new_qty = pos.qty - qty
            abs_old = abs(pos.qty)
            abs_new = abs(new_qty)
            if abs_new > 0:
                pos.avg_cost = (abs_old * pos.avg_cost + qty * price) / abs_new
            pos.qty = new_qty
    # last_price + market_value must follow qty on every fill, otherwise
    # partial fills leave market_value frozen at the first chunk's value.
    pos.last_price = price
    pos.market_value = pos.qty * price
    await session.flush()


async def _update_order_status_from_fills(
    *,
    session: AsyncSession,
    order: _OrderRow,
) -> None:
    """Recompute status based on cumulative filled qty."""
    sum_stmt = select(_func.coalesce(_func.sum(_FillRow.qty), 0)).where(
        _FillRow.order_id == order.id
    )
    filled_qty = Decimal(str((await session.execute(sum_stmt)).scalar_one()))

    if filled_qty >= order.qty:
        order.status = "filled"
        last_at_stmt = (
            select(_FillRow.filled_at)
            .where(_FillRow.order_id == order.id)
            .order_by(_FillRow.filled_at.desc())
            .limit(1)
        )
        order.filled_at = (await session.execute(last_at_stmt)).scalar_one()
    elif filled_qty > 0:
        order.status = "partial"
    await session.flush()


def _default_broker_factory(settings: Settings) -> BrokerFactory:
    from tradingtool.clients.brokers.alpaca import AlpacaBroker

    def _make(mode: Literal["paper", "live"]) -> BaseBroker:
        return AlpacaBroker(mode=mode, settings=settings)

    return _make
