"""Dashboard service — aggregates DB state for the home page.

Pure aggregator helpers (`compute_totals`, `max_drawdown_from_curve`,
`build_strategy_cards`) are testable without a DB. DB-backed helpers
(`build_equity_curve`, `build_alerts`, `get_dashboard_summary`) read
SQLAlchemy state.
"""

from __future__ import annotations

import logging
from collections.abc import Sequence
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from tradingtool.models import DailySnapshot as _SnapRow
from tradingtool.models import Market as _MarketRow
from tradingtool.models import NewsEvent as _NewsRow
from tradingtool.models import Strategy as _StrategyRow
from tradingtool.models import SystemSetting as _SettingRow
from tradingtool.schemas.dashboard import (
    DashboardAlert,
    DashboardEquityPoint,
    DashboardSummary,
    DashboardTotals,
    StrategyCard,
)
from tradingtool.services.runtime_settings_service import get_live_kill_reason
from tradingtool.services.system_kill_switch import (
    is_live_kill_engaged,
)
from tradingtool.settings import get_settings

logger = logging.getLogger(__name__)

_WINDOW_DAYS = 30


def max_drawdown_from_curve(curve: Sequence[DashboardEquityPoint]) -> float:
    """Signed max drawdown over total equity (live + paper). 0 if <2 points."""
    if len(curve) < 2:
        return 0.0
    running_max = float("-inf")
    min_dd = 0.0
    for pt in curve:
        total = float(pt.equity_live + pt.equity_paper)
        running_max = max(running_max, total)
        if running_max > 0:
            dd = (total / running_max) - 1.0
            min_dd = min(min_dd, dd)
    return min_dd


def compute_totals(
    *,
    equity_curve: Sequence[DashboardEquityPoint],
    asof: date,
) -> DashboardTotals:
    """Reduce the trailing-window curve into the dashboard headline numbers."""
    del asof  # window already enforced by build_equity_curve
    if not equity_curve:
        return DashboardTotals(
            total_equity=Decimal("0"),
            total_equity_live=Decimal("0"),
            total_equity_paper=Decimal("0"),
            total_cash=Decimal("0"),
            total_cash_live=Decimal("0"),
            total_cash_paper=Decimal("0"),
            pnl_today_live=Decimal("0"),
            pnl_30d=Decimal("0"),
            max_drawdown_30d=0.0,
        )
    latest = equity_curve[-1]
    total_equity = latest.equity_live + latest.equity_paper
    total_cash = latest.cash_live + latest.cash_paper
    pnl_today_live = (
        latest.equity_live - equity_curve[-2].equity_live
        if len(equity_curve) >= 2
        else Decimal("0")
    )
    first = equity_curve[0]
    pnl_30d = total_equity - (first.equity_live + first.equity_paper)
    return DashboardTotals(
        total_equity=total_equity,
        total_equity_live=latest.equity_live,
        total_equity_paper=latest.equity_paper,
        total_cash=total_cash,
        total_cash_live=latest.cash_live,
        total_cash_paper=latest.cash_paper,
        pnl_today_live=pnl_today_live,
        pnl_30d=pnl_30d,
        max_drawdown_30d=max_drawdown_from_curve(equity_curve),
    )


def build_strategy_cards(
    *,
    strategies: Sequence[Any],
    snapshots: Sequence[Any],
    asof: date,
    window_days: int = _WINDOW_DAYS,
    halt_reasons: dict[str, str] | None = None,
) -> list[StrategyCard]:
    """One card per strategy, populated from the latest snapshot row in the window.

    Inputs are duck-typed: any object exposing the right attributes works,
    so this helper is testable without SQLAlchemy.
    """
    window_start = asof - timedelta(days=window_days)
    by_name: dict[str, list[Any]] = {}
    for snap in snapshots:
        if snap.asof < window_start or snap.asof > asof:
            continue
        by_name.setdefault(snap.strategy_name, []).append(snap)
    for snaps in by_name.values():
        snaps.sort(key=lambda s: s.asof)

    cards: list[StrategyCard] = []
    for s in strategies:
        snaps = by_name.get(s.name, [])
        cash: Decimal | None
        equity: Decimal | None
        pnl_today: Decimal | None
        pnl_30d: Decimal | None
        drawdown: float | None
        sparkline: list[float] = []
        if snaps:
            latest = snaps[-1]
            window_first = snaps[0]
            cash = latest.cash
            equity = latest.equity
            pnl_today = latest.pnl_day
            pnl_30d = latest.equity - window_first.equity
            drawdown = float(latest.drawdown)
            sparkline = [float(x.equity) for x in snaps]
        else:
            # No EOD snapshot yet (typically the first day of paper trading,
            # before the 00:10 UTC snapshot job has run). Cash has a live
            # fallback on the strategies row; equity/P&L don't, so they
            # stay None until the first snapshot lands.
            cash = getattr(s, "cash_balance", None)
            equity = None
            pnl_today = None
            pnl_30d = None
            drawdown = None
        markets = list(s.markets or [])
        cards.append(
            StrategyCard(
                name=s.name,
                mode=s.mode,
                status=s.status,
                market=markets[0] if markets else "",
                capital_allocated=s.capital_allocated,
                capital_currency=s.capital_currency,
                cash=cash,
                equity=equity,
                pnl_today=pnl_today,
                pnl_30d=pnl_30d,
                drawdown=drawdown,
                sparkline=sparkline,
                is_paper_twin=s.name.endswith("_paper_twin"),
                halted_reason=(halt_reasons or {}).get(s.name) if s.status == "halted" else None,
            )
        )
    return cards


async def build_equity_curve(
    *,
    session: AsyncSession,
    asof: date,
    window_days: int = _WINDOW_DAYS,
) -> list[DashboardEquityPoint]:
    """Per-asof totals over the trailing window, split by mode (excluding _paper_twin shadows)."""
    window_start = asof - timedelta(days=window_days)
    stmt = (
        select(_SnapRow.asof, _SnapRow.mode, _SnapRow.equity, _SnapRow.cash)
        .where(_SnapRow.asof >= window_start)
        .where(_SnapRow.asof <= asof)
        .where(_SnapRow.strategy_name.not_like("%_paper_twin"))
        .order_by(_SnapRow.asof)
    )
    rows = (await session.execute(stmt)).all()
    by_asof: dict[date, dict[str, dict[str, Decimal]]] = {}
    for row_asof, mode, equity, cash in rows:
        bucket = by_asof.setdefault(
            row_asof,
            {
                "live": {"equity": Decimal("0"), "cash": Decimal("0")},
                "paper": {"equity": Decimal("0"), "cash": Decimal("0")},
            },
        )
        bucket[mode]["equity"] = bucket[mode].get("equity", Decimal("0")) + equity
        bucket[mode]["cash"] = bucket[mode].get("cash", Decimal("0")) + cash
    return [
        DashboardEquityPoint(
            asof=d,
            equity_live=by_asof[d]["live"]["equity"],
            equity_paper=by_asof[d]["paper"]["equity"],
            cash_live=by_asof[d]["live"]["cash"],
            cash_paper=by_asof[d]["paper"]["cash"],
        )
        for d in sorted(by_asof)
    ]


async def _load_halt_reasons(session: AsyncSession) -> dict[str, str]:
    rows = (
        (await session.execute(select(_SettingRow).where(_SettingRow.key.like("halt_reason:%"))))
        .scalars()
        .all()
    )
    out: dict[str, str] = {}
    for row in rows:
        name = row.key.removeprefix("halt_reason:")
        reason = row.value.get("reason")
        if reason:
            out[name] = str(reason)
    return out


def _resolve_unconverted_currency(
    strategies: Sequence[_StrategyRow],
    market_currencies: Sequence[str],
    fallback: str,
) -> str:
    primary = [s.capital_currency for s in strategies if not s.name.endswith("_paper_twin")]
    if primary:
        counts: dict[str, int] = {}
        for c in primary:
            counts[c] = counts.get(c, 0) + 1
        return max(counts.items(), key=lambda kv: kv[1])[0]
    if market_currencies:
        return market_currencies[0]
    return fallback


async def build_alerts(
    *,
    session: AsyncSession,
    halt_reasons: dict[str, str] | None = None,
) -> list[DashboardAlert]:
    """Current operational alerts — halted strategies + system kill switch
    + recent (last 24h) news-driven halts."""
    alerts: list[DashboardAlert] = []
    reasons = halt_reasons if halt_reasons is not None else await _load_halt_reasons(session)
    if await is_live_kill_engaged(session=session):
        kill_reason = await get_live_kill_reason(session)
        detail = (
            f"{kill_reason} Clear live_kill_engaged on the Settings page."
            if kill_reason
            else "Live orders are blocked. Clear live_kill_engaged on the Settings page."
        )
        alerts.append(
            DashboardAlert(
                kind="system_kill_engaged",
                title="System live kill switch is engaged",
                detail=detail,
                url="/settings",
            )
        )

    # News-driven halts pinned ABOVE generic strategy halts (more
    # time-sensitive). Last 24h, action_taken='halt'.
    cutoff = datetime.now(UTC) - timedelta(hours=24)
    news_stmt = (
        select(_NewsRow)
        .where(_NewsRow.action_taken == "halt")
        .where(_NewsRow.actioned_at >= cutoff)
        .order_by(_NewsRow.actioned_at.desc())
    )
    news_rows = (await session.execute(news_stmt)).scalars().all()
    for n in news_rows:
        alerts.append(
            DashboardAlert(
                kind="news_action",
                title=f"News halt: {n.action_strategy}",
                detail=f"{n.headline[:200]} ({n.action_ticker})",
                strategy_name=n.action_strategy,
                url=n.url or "",
            )
        )

    # ---- ticker_quarantined alerts (v2 news layer) -------------------
    from tradingtool.services import quarantine_service as _qs

    active = await _qs.list_active(session)
    by_strategy: dict[str, list[Any]] = {}
    for row in active:
        by_strategy.setdefault(row.strategy_name, []).append(row)
    for strategy_name, rows in sorted(by_strategy.items()):
        soonest = min(rows, key=lambda r: r.expires_at)
        ticker_list = ", ".join(sorted(r.ticker for r in rows))
        alerts.append(
            DashboardAlert(
                kind="ticker_quarantined",
                title=f"{strategy_name}: {len(rows)} ticker{'s' if len(rows) > 1 else ''} quarantined",
                detail=f"{ticker_list} (soonest expiry: {soonest.expires_at.isoformat()})",
                strategy_name=strategy_name,
                url=f"/strategies/{strategy_name}#quarantines",
            )
        )

    halted_stmt = (
        select(_StrategyRow).where(_StrategyRow.status == "halted").order_by(_StrategyRow.name)
    )
    halted = (await session.execute(halted_stmt)).scalars().all()
    for s in halted:
        reason = reasons.get(s.name)
        reason_suffix = f" ({reason})" if reason else ""
        alerts.append(
            DashboardAlert(
                kind="strategy_halted",
                title=f"Strategy halted: {s.name}",
                detail=f"mode={s.mode}{reason_suffix}; inspect or unhalt on the strategy page.",
                strategy_name=s.name,
                url=f"/strategies/{s.name}",
            )
        )
    return alerts


async def get_dashboard_summary(
    *,
    session: AsyncSession,
    asof: date | None = None,
    window_days: int = _WINDOW_DAYS,
) -> DashboardSummary:
    """Single round-trip aggregator powering GET /dashboard/summary."""
    today = asof or datetime.now(UTC).date()

    equity_curve = await build_equity_curve(session=session, asof=today, window_days=window_days)
    totals = compute_totals(equity_curve=equity_curve, asof=today)

    strategies_stmt = select(_StrategyRow).order_by(_StrategyRow.name)
    strategies = list((await session.execute(strategies_stmt)).scalars().all())
    market_currencies = list(
        (await session.execute(select(_MarketRow.currency).order_by(_MarketRow.code)))
        .scalars()
        .all()
    )
    currency = _resolve_unconverted_currency(
        strategies,
        market_currencies,
        get_settings().reporting_currency,
    )

    snap_stmt = (
        select(_SnapRow)
        .where(_SnapRow.asof >= today - timedelta(days=window_days))
        .where(_SnapRow.asof <= today)
        .order_by(_SnapRow.asof)
    )
    snapshots = list((await session.execute(snap_stmt)).scalars().all())
    halt_reasons = await _load_halt_reasons(session)
    cards = build_strategy_cards(
        strategies=strategies,
        snapshots=snapshots,
        asof=today,
        window_days=window_days,
        halt_reasons=halt_reasons,
    )

    alerts = await build_alerts(session=session, halt_reasons=halt_reasons)

    return DashboardSummary(
        asof=today,
        window_days=window_days,
        currency=currency,
        fx_converted=False,
        totals=totals,
        equity_curve=equity_curve,
        strategies=cards,
        alerts=alerts,
    )


__all__ = [
    "compute_totals",
    "max_drawdown_from_curve",
    "build_strategy_cards",
    "build_equity_curve",
    "build_alerts",
    "get_dashboard_summary",
]
