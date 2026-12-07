"""strategies_service — read aggregators + halt/unhalt actions for /strategies/*."""

from __future__ import annotations

import logging
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from tradingtool.models import DailySnapshot as _SnapRow
from tradingtool.models import Fill as _FillRow
from tradingtool.models import Order as _OrderRow
from tradingtool.models import Position as _PositionRow
from tradingtool.models import Signal as _SigRow
from tradingtool.models import Strategy as _StrategyRow
from tradingtool.models import SystemSetting as _SettingRow
from tradingtool.schemas.strategies import (
    StrategyActivityItem,
    StrategyCriteriaResponse,
    StrategyCriterionResult,
    StrategyDetail,
    StrategyDriftResponse,
    StrategyEquityOverlay,
    StrategyEquityRow,
    StrategyListItem,
    StrategyMode,
    StrategyPositionRow,
)
from tradingtool.services.drift_monitor import compute_drift
from tradingtool.services.promotion_service import evaluate_promotion_criteria
from tradingtool.strategies import resolve_strategy_class

logger = logging.getLogger(__name__)


class StrategyNotFound(Exception):  # noqa: N818 -- state-descriptive name
    """Raised when a /strategies/{name} request hits no row."""


class StrategyStateError(Exception):
    """Raised on halt/unhalt when the current status forbids the action."""


def _sharpe_from_pnl_series(daily_pnls: list[float]) -> float | None:
    """Annualized Sharpe (rf=0) of a daily P&L series. None on <2 points."""
    if len(daily_pnls) < 2:
        return None
    n = len(daily_pnls)
    mean = sum(daily_pnls) / n
    variance = sum((x - mean) ** 2 for x in daily_pnls) / (n - 1)
    if variance <= 0:
        return None
    std = variance**0.5
    return float((mean / std) * (252**0.5))


def _max_dd_from_equity(equities: list[Decimal]) -> float | None:
    """Signed max drawdown over the equity series. None if <2 points."""
    if len(equities) < 2:
        return None
    running_max = float("-inf")
    min_dd = 0.0
    for eq in equities:
        running_max = max(running_max, float(eq))
        if running_max > 0:
            dd = (float(eq) / running_max) - 1.0
            min_dd = min(min_dd, dd)
    return min_dd


def _twin_name(name: str) -> str:
    return f"{name}_paper_twin"


def _halt_key(name: str) -> str:
    return f"halt_reason:{name}"


async def record_halt_reason(
    session: AsyncSession,
    *,
    strategy_name: str,
    reason: str,
    by: str,
) -> None:
    now = datetime.now(UTC)
    payload = {"reason": reason, "by": by, "at": now.isoformat()}
    stmt = pg_insert(_SettingRow).values(
        key=_halt_key(strategy_name),
        value=payload,
        updated_by=by,
        updated_at=now,
    )
    stmt = stmt.on_conflict_do_update(
        index_elements=["key"],
        set_={
            "value": stmt.excluded.value,
            "updated_by": by,
            "updated_at": now,
        },
    )
    await session.execute(stmt)


async def clear_halt_reason(session: AsyncSession, *, strategy_name: str) -> None:
    await session.execute(delete(_SettingRow).where(_SettingRow.key == _halt_key(strategy_name)))


async def _load_halt_meta(
    session: AsyncSession,
) -> dict[str, tuple[str | None, str | None, datetime | None]]:
    rows = (
        (await session.execute(select(_SettingRow).where(_SettingRow.key.like("halt_reason:%"))))
        .scalars()
        .all()
    )
    out: dict[str, tuple[str | None, str | None, datetime | None]] = {}
    for r in rows:
        name = r.key.removeprefix("halt_reason:")
        reason = str(r.value["reason"]) if r.value.get("reason") else None
        by = str(r.value["by"]) if r.value.get("by") else r.updated_by
        out[name] = (reason, by, r.updated_at)
    return out


async def list_strategies(*, session: AsyncSession) -> list[StrategyListItem]:
    """Registry rows + per-strategy aggregated metrics over all-time snapshots."""
    strategies_stmt = select(_StrategyRow).order_by(_StrategyRow.name)
    strategies = list((await session.execute(strategies_stmt)).scalars().all())

    snap_stmt = select(_SnapRow).order_by(_SnapRow.asof)
    snaps_all = list((await session.execute(snap_stmt)).scalars().all())
    by_name: dict[str, list[_SnapRow]] = {}
    for snap in snaps_all:
        by_name.setdefault(snap.strategy_name, []).append(snap)

    last_signal_stmt = select(_SigRow.strategy_name, _SigRow.emitted_at).order_by(
        _SigRow.emitted_at.desc()
    )
    last_signals: dict[str, datetime] = {}
    for name, emitted_at in (await session.execute(last_signal_stmt)).all():
        last_signals.setdefault(name, emitted_at)

    halt_meta = await _load_halt_meta(session)

    items: list[StrategyListItem] = []
    for s in strategies:
        snaps = by_name.get(s.name, [])
        equity: Decimal | None
        pnl_today: Decimal | None
        pnl_all_time: Decimal | None
        sharpe: float | None
        max_dd: float | None
        if snaps:
            latest = snaps[-1]
            first = snaps[0]
            equity = latest.equity
            pnl_today = latest.pnl_day
            pnl_all_time = latest.equity - first.equity
            daily_pnls = [float(x.pnl_day) for x in snaps]
            equities = [x.equity for x in snaps]
            sharpe = _sharpe_from_pnl_series(daily_pnls)
            max_dd = _max_dd_from_equity(equities)
        else:
            equity = None
            pnl_today = None
            pnl_all_time = None
            sharpe = None
            max_dd = None
        h_reason = halt_meta.get(s.name, (None, None, None))[0] if s.status == "halted" else None
        items.append(
            StrategyListItem(
                name=s.name,
                mode=s.mode,
                status=s.status,
                markets=list(s.markets or []),
                capital_allocated=s.capital_allocated,
                capital_currency=s.capital_currency,
                equity=equity,
                pnl_today=pnl_today,
                pnl_all_time=pnl_all_time,
                sharpe=sharpe,
                max_drawdown=max_dd,
                last_signal_at=last_signals.get(s.name),
                is_paper_twin=s.name.endswith("_paper_twin"),
                halted_reason=h_reason,
            )
        )
    return items


async def get_strategy_detail(*, session: AsyncSession, strategy_name: str) -> StrategyDetail:
    row = (
        await session.execute(select(_StrategyRow).where(_StrategyRow.name == strategy_name))
    ).scalar_one_or_none()
    if row is None:
        raise StrategyNotFound(strategy_name)

    snaps = list(
        (
            await session.execute(
                select(_SnapRow)
                .where(_SnapRow.strategy_name == strategy_name)
                .order_by(_SnapRow.asof)
            )
        )
        .scalars()
        .all()
    )
    cash_balance: Decimal | None = row.cash_balance
    equity: Decimal | None = None
    pnl_today: Decimal | None = None
    pnl_all_time: Decimal | None = None
    sharpe: float | None = None
    max_dd: float | None = None
    if snaps:
        latest = snaps[-1]
        first = snaps[0]
        cash_balance = latest.cash
        equity = latest.equity
        pnl_today = latest.pnl_day
        pnl_all_time = latest.equity - first.equity
        sharpe = _sharpe_from_pnl_series([float(x.pnl_day) for x in snaps])
        max_dd = _max_dd_from_equity([x.equity for x in snaps])

    h_reason: str | None = None
    h_by: str | None = None
    h_at: datetime | None = None
    if row.status == "halted":
        halt_row = (
            await session.execute(
                select(_SettingRow).where(_SettingRow.key == _halt_key(strategy_name))
            )
        ).scalar_one_or_none()
        if halt_row is not None:
            h_reason = str(halt_row.value["reason"]) if halt_row.value.get("reason") else None
            h_by = str(halt_row.value["by"]) if halt_row.value.get("by") else halt_row.updated_by
            h_at = halt_row.updated_at

    return StrategyDetail(
        name=row.name,
        mode=row.mode,
        status=row.status,
        markets=list(row.markets or []),
        capital_allocated=row.capital_allocated,
        capital_currency=row.capital_currency,
        cash_balance=cash_balance,
        equity=equity,
        pnl_today=pnl_today,
        pnl_all_time=pnl_all_time,
        sharpe=sharpe,
        max_drawdown=max_dd,
        halted_reason=h_reason,
        halted_by=h_by,
        halted_at=h_at,
        is_paper_twin=row.name.endswith("_paper_twin"),
        config=dict(row.config or {}),
        promotion_criteria=dict(row.promotion_criteria or {}),
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


async def halt_strategy(*, session: AsyncSession, strategy_name: str, reason: str, by: str) -> None:
    row = (
        await session.execute(select(_StrategyRow).where(_StrategyRow.name == strategy_name))
    ).scalar_one_or_none()
    if row is None:
        raise StrategyNotFound(strategy_name)
    if row.status == "halted":
        raise StrategyStateError(f"{strategy_name!r} is already halted")
    row.status = "halted"
    await record_halt_reason(session, strategy_name=strategy_name, reason=reason, by=by)
    await session.flush()
    from tradingtool.services import realtime_bus as _rb

    await _rb.publish(session, "strategy_halted", key=strategy_name)
    logger.warning(
        "strategy_halt strategy=%s by=%s reason=%s",
        strategy_name,
        by,
        reason,
    )


async def unhalt_strategy(*, session: AsyncSession, strategy_name: str, by: str) -> None:
    row = (
        await session.execute(select(_StrategyRow).where(_StrategyRow.name == strategy_name))
    ).scalar_one_or_none()
    if row is None:
        raise StrategyNotFound(strategy_name)
    if row.status != "halted":
        raise StrategyStateError(f"{strategy_name!r} is not halted (status={row.status!r})")
    row.status = "enabled"
    await clear_halt_reason(session, strategy_name=strategy_name)
    await session.flush()
    from tradingtool.services import realtime_bus as _rb

    await _rb.publish(session, "strategy_halted", key=strategy_name)
    logger.warning("strategy_unhalt strategy=%s by=%s", strategy_name, by)


async def get_strategy_equity(
    *,
    session: AsyncSession,
    strategy_name: str,
    window_days: int = 90,
) -> StrategyEquityOverlay:
    """Equity curve for the strategy + its paper twin (if live) over the window."""
    strategy_row = (
        await session.execute(select(_StrategyRow).where(_StrategyRow.name == strategy_name))
    ).scalar_one_or_none()
    effective_mode: StrategyMode = (
        "paper" if (strategy_row is not None and strategy_row.mode == "paper") else "live"
    )

    end = datetime.now(UTC).date()
    start = end - timedelta(days=window_days)
    names = (
        [strategy_name] if effective_mode == "paper" else [strategy_name, _twin_name(strategy_name)]
    )
    stmt = (
        select(_SnapRow)
        .where(_SnapRow.strategy_name.in_(names))
        .where(_SnapRow.asof >= start)
        .where(_SnapRow.asof <= end)
        .order_by(_SnapRow.asof)
    )
    rows = list((await session.execute(stmt)).scalars().all())
    live_rows: list[StrategyEquityRow] = []
    paper_rows: list[StrategyEquityRow] = []
    for r in rows:
        item = StrategyEquityRow(asof=r.asof, equity=r.equity, drawdown=float(r.drawdown))
        if effective_mode == "paper":
            paper_rows.append(item)
        elif r.strategy_name == strategy_name:
            live_rows.append(item)
        else:
            paper_rows.append(item)
    return StrategyEquityOverlay(mode=effective_mode, live=live_rows, paper=paper_rows)


async def get_strategy_drift(
    *,
    session: AsyncSession,
    strategy_name: str,
) -> StrategyDriftResponse:
    row = (
        await session.execute(select(_StrategyRow).where(_StrategyRow.name == strategy_name))
    ).scalar_one_or_none()
    if row is None:
        raise StrategyNotFound(strategy_name)
    if row.mode != "live":
        raise StrategyStateError(f"{strategy_name!r} is not in live mode")
    report = await compute_drift(session=session, live_strategy_name=strategy_name)
    return StrategyDriftResponse(
        live_strategy_name=report.live_strategy_name,
        twin_strategy_name=report.twin_strategy_name,
        asof=report.asof,
        signal_match_pct=report.signal_match_pct,
        max_fill_price_diff_bps=report.max_fill_price_diff_bps,
        pnl_gap_pct=report.pnl_gap_pct,
    )


async def get_strategy_positions(
    *, session: AsyncSession, strategy_name: str
) -> list[StrategyPositionRow]:
    stmt = (
        select(_PositionRow)
        .where(_PositionRow.strategy_name == strategy_name)
        .order_by(_PositionRow.market_code, _PositionRow.ticker)
    )
    rows = list((await session.execute(stmt)).scalars().all())
    return [
        StrategyPositionRow(
            market=r.market_code,
            ticker=r.ticker,
            qty=r.qty,
            avg_cost=r.avg_cost,
            last_price=r.last_price,
            market_value=r.market_value,
            currency=r.currency,
        )
        for r in rows
    ]


async def get_strategy_activity(
    *,
    session: AsyncSession,
    strategy_name: str,
    limit: int = 50,
) -> list[StrategyActivityItem]:
    """Most recent signals/orders/fills for the strategy, merged + sorted desc."""
    sig_stmt = (
        select(_SigRow)
        .where(_SigRow.strategy_name == strategy_name)
        .order_by(_SigRow.emitted_at.desc())
        .limit(limit)
    )
    signals = list((await session.execute(sig_stmt)).scalars().all())

    order_stmt = (
        select(_OrderRow)
        .where(_OrderRow.strategy_name == strategy_name)
        .order_by(_OrderRow.created_at.desc())
        .limit(limit)
    )
    orders = list((await session.execute(order_stmt)).scalars().all())

    order_ids = [o.id for o in orders]
    fills: list[_FillRow] = []
    if order_ids:
        fill_stmt = (
            select(_FillRow)
            .where(_FillRow.order_id.in_(order_ids))
            .order_by(_FillRow.filled_at.desc())
            .limit(limit)
        )
        fills = list((await session.execute(fill_stmt)).scalars().all())

    items = list(merge_activity(signals=signals, orders=orders, fills=fills))
    items.sort(key=lambda it: it.at, reverse=True)
    return items[:limit]


def merge_activity(
    *,
    signals: list[Any],
    orders: list[Any],
    fills: list[Any],
) -> list[StrategyActivityItem]:
    """Pure merge function — duck-typed for unit testability."""
    out: list[StrategyActivityItem] = []
    for s in signals:
        raw = dict(s.raw or {})
        out.append(
            StrategyActivityItem(
                kind="signal",
                at=s.emitted_at,
                asof=s.asof,
                summary=f"{s.signal_type} {s.ticker}".strip(),
                detail={
                    "signal_type": s.signal_type,
                    "ticker": s.ticker,
                    "target": str(s.target) if s.target is not None else None,
                    "raw": raw,
                    "mode": s.mode,
                },
            )
        )
    for o in orders:
        out.append(
            StrategyActivityItem(
                kind="order",
                at=o.created_at,
                summary=f"{o.side} {o.qty} {o.ticker} ({o.status})",
                detail={
                    "id": o.id,
                    "side": o.side,
                    "qty": str(o.qty),
                    "ticker": o.ticker,
                    "status": o.status,
                    "order_type": o.order_type,
                    "mode": o.mode,
                },
            )
        )
    for f in fills:
        out.append(
            StrategyActivityItem(
                kind="fill",
                at=f.filled_at,
                summary=f"filled {f.qty} @ {f.price}",
                detail={
                    "order_id": f.order_id,
                    "qty": str(f.qty),
                    "price": str(f.price),
                    "fee": str(f.fee),
                    "currency": f.currency,
                },
            )
        )
    return out


async def get_strategy_criteria(
    *, session: AsyncSession, strategy_name: str
) -> StrategyCriteriaResponse:
    row = (
        await session.execute(select(_StrategyRow).where(_StrategyRow.name == strategy_name))
    ).scalar_one_or_none()
    if row is None:
        raise StrategyNotFound(strategy_name)
    try:
        resolve_strategy_class(strategy_name)
    except KeyError as exc:
        raise StrategyNotFound(strategy_name) from exc
    evaluation = await evaluate_promotion_criteria(session=session, strategy_name=strategy_name)
    return StrategyCriteriaResponse(
        strategy_name=evaluation.strategy_name,
        evaluated_at_asof=evaluation.evaluated_at_asof,
        all_passed=evaluation.all_passed,
        criteria=[
            StrategyCriterionResult(
                name=c.name,
                threshold=c.threshold,
                actual=c.actual,
                passed=c.passed,
                reason=c.reason,
            )
            for c in evaluation.criteria
        ],
    )


__all__ = [
    "StrategyNotFound",
    "StrategyStateError",
    "list_strategies",
    "get_strategy_detail",
    "get_strategy_equity",
    "get_strategy_positions",
    "get_strategy_activity",
    "get_strategy_criteria",
    "halt_strategy",
    "unhalt_strategy",
    "merge_activity",
]
