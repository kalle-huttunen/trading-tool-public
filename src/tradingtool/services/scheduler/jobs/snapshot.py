"""eod_snapshot_job — write daily_snapshots + auto-halt on daily-loss-cap.

Per market, 1h after close. For each strategy in this market:
  - Mark positions to market using today's close from market_data_daily
  - Compute equity = cash_balance (from ledger) + mark_to_market
  - Look up yesterday's snapshot to compute pnl_day, drawdown
  - INSERT/UPDATE the snapshot row
  - If pnl_day / prior_equity < -RiskConfig.max_daily_loss_pct: halt the strategy
"""

from __future__ import annotations

import logging
from datetime import UTC, date, datetime
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from tradingtool.db import get_session
from tradingtool.models import DailySnapshot as _SnapRow
from tradingtool.models import MarketDataDaily as _BarRow
from tradingtool.models import Position as _PositionRow
from tradingtool.models import Strategy as _StrategyRow
from tradingtool.services import cash_ledger_service as _cash_ledger
from tradingtool.strategies import get_strategy

logger = logging.getLogger(__name__)


async def eod_snapshot_job(
    *,
    market_code: str,
    asof: date | None = None,
    session: AsyncSession | None = None,
) -> int:
    """Write daily_snapshots rows + enforce daily-loss-cap.

    Returns the number of strategies snapshotted.
    """
    asof_today = asof or datetime.now(UTC).date()
    if session is not None:
        return await _run(market_code=market_code, asof=asof_today, session=session)
    async with get_session() as new_session:
        n = await _run(market_code=market_code, asof=asof_today, session=new_session)
        await new_session.commit()
        return n


async def _run(
    *,
    market_code: str,
    asof: date,
    session: AsyncSession,
) -> int:
    stmt = select(_StrategyRow).where(_StrategyRow.markets.contains([market_code]))
    strategies = (await session.execute(stmt)).scalars().all()
    snapshotted = 0
    for strategy_row in strategies:
        await _snapshot_strategy(
            session=session,
            strategy_row=strategy_row,
            market_code=market_code,
            asof=asof,
        )
        snapshotted += 1
    await _check_system_kill_switch(session=session)
    logger.info(
        "eod_snapshot_ok market=%s asof=%s strategies=%d",
        market_code,
        asof,
        snapshotted,
    )
    return snapshotted


async def _check_system_kill_switch(*, session: AsyncSession) -> None:
    """If aggregate live drawdown > SYSTEM_MAX_LIVE_DRAWDOWN, engage kill switch."""
    from tradingtool.services.system_kill_switch import (
        aggregate_live_equity_by_asof,
        compute_aggregate_live_drawdown,
        engage_live_kill_switch,
        is_live_kill_engaged,
    )
    from tradingtool.settings import get_settings

    if await is_live_kill_engaged(session=session):
        return
    equity_series = await aggregate_live_equity_by_asof(session=session)
    if len(equity_series) < 2:
        return
    drawdown = compute_aggregate_live_drawdown(equity_series=equity_series)
    cap = float(get_settings().system_max_live_drawdown)
    if abs(drawdown) > cap:
        await engage_live_kill_switch(
            session=session,
            reason=f"aggregate_live_drawdown={drawdown:.4f} exceeds cap={cap:.4f}",
        )


async def _snapshot_strategy(
    *,
    session: AsyncSession,
    strategy_row: _StrategyRow,
    market_code: str,
    asof: date,
) -> None:
    pos_stmt = (
        select(_PositionRow)
        .where(_PositionRow.strategy_name == strategy_row.name)
        .where(_PositionRow.market_code == market_code)
        .where(_PositionRow.mode == strategy_row.mode)
    )
    positions = (await session.execute(pos_stmt)).scalars().all()

    closes: dict[str, Decimal] = {}
    if positions:
        tickers = [p.ticker for p in positions]
        bars_stmt = select(_BarRow.ticker, _BarRow.close).where(
            _BarRow.market_code == market_code,
            _BarRow.asof == asof,
            _BarRow.ticker.in_(tickers),
        )
        for ticker, close in (await session.execute(bars_stmt)).all():
            closes[ticker] = close

    mark_to_market = Decimal("0")
    positions_snapshot: dict[str, dict[str, str]] = {}
    for pos in positions:
        close = closes.get(pos.ticker, pos.avg_cost)
        mark_to_market += pos.qty * close
        positions_snapshot[pos.ticker] = {
            "qty": str(pos.qty),
            "avg_cost": str(pos.avg_cost),
            "close": str(close),
            "market_value": str(pos.qty * close),
        }
        pos.last_price = close
        pos.market_value = pos.qty * close

    capital = (
        strategy_row.capital_allocated if strategy_row.capital_allocated > 0 else Decimal("10000")
    )
    cash = await _cash_ledger.get_cash_balance(session, strategy_name=strategy_row.name)
    equity = cash + mark_to_market

    prior_stmt = (
        select(_SnapRow)
        .where(_SnapRow.strategy_name == strategy_row.name)
        .where(_SnapRow.market_code == market_code)
        .where(_SnapRow.mode == strategy_row.mode)
        .where(_SnapRow.asof < asof)
        .order_by(_SnapRow.asof.desc())
        .limit(1)
    )
    prior = (await session.execute(prior_stmt)).scalar_one_or_none()
    prior_equity = prior.equity if prior is not None else capital
    pnl_day = equity - prior_equity
    pnl_cum = prior.pnl_cumulative + pnl_day if prior is not None else pnl_day

    max_equity_stmt = (
        select(_SnapRow.equity)
        .where(_SnapRow.strategy_name == strategy_row.name)
        .where(_SnapRow.market_code == market_code)
        .where(_SnapRow.mode == strategy_row.mode)
        .order_by(_SnapRow.equity.desc())
        .limit(1)
    )
    historical_max = (await session.execute(max_equity_stmt)).scalar_one_or_none()
    running_max = max(historical_max or capital, equity)
    drawdown = (equity / running_max) - Decimal("1") if running_max > 0 else Decimal("0")

    stmt = pg_insert(_SnapRow).values(
        strategy_name=strategy_row.name,
        market_code=market_code,
        mode=strategy_row.mode,
        asof=asof,
        equity=equity,
        cash=cash,
        pnl_day=pnl_day,
        pnl_cumulative=pnl_cum,
        drawdown=drawdown,
        positions_snapshot=positions_snapshot,
    )
    stmt = stmt.on_conflict_do_update(
        index_elements=["strategy_name", "market_code", "mode", "asof"],
        set_={
            "equity": stmt.excluded.equity,
            "cash": stmt.excluded.cash,
            "pnl_day": stmt.excluded.pnl_day,
            "pnl_cumulative": stmt.excluded.pnl_cumulative,
            "drawdown": stmt.excluded.drawdown,
            "positions_snapshot": stmt.excluded.positions_snapshot,
        },
    )
    await session.execute(stmt)
    await session.flush()

    # Auto-halt on daily-loss-cap breach.
    if prior_equity > 0 and pnl_day < 0:
        import contextlib

        cls = None
        with contextlib.suppress(KeyError):
            cls = get_strategy(strategy_row.name)
        if cls is not None:
            loss_pct = abs(pnl_day) / prior_equity
            if loss_pct > Decimal(str(cls.risk.max_daily_loss_pct)):
                strategy_row.status = "halted"
                from tradingtool.services.strategies_service import record_halt_reason

                await record_halt_reason(
                    session,
                    strategy_name=strategy_row.name,
                    reason=(
                        f"daily loss {float(loss_pct):.2%} exceeded cap "
                        f"{cls.risk.max_daily_loss_pct:.2%}"
                    ),
                    by="eod_snapshot",
                )
                await session.flush()
                logger.warning(
                    "eod_snapshot_auto_halt strategy=%s loss_pct=%.4f cap=%.4f",
                    strategy_row.name,
                    float(loss_pct),
                    cls.risk.max_daily_loss_pct,
                )

    from tradingtool.services import realtime_bus as _rb

    await _rb.publish(session, "snapshot_written", key=strategy_row.name)
