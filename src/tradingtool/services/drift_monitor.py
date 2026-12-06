"""Drift monitor — compares a live strategy against its paper twin.

Three metrics (spec sec 14.4):
  - signal_match_pct: fraction of asof dates where the set of
    (ticker, signal_type, target) tuples matches between live and twin
  - max_fill_price_diff_bps: maximum |live_price - twin_price| / mean
    across all (ticker, asof_date) pairs filled in both modes
  - pnl_gap_pct: (live_pnl - twin_pnl) / abs(twin_pnl) over the latest
    30-day overlap window
"""

from __future__ import annotations

import logging
from datetime import date, timedelta
from decimal import Decimal

from pydantic import BaseModel, ConfigDict
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from tradingtool.models import DailySnapshot as _SnapRow
from tradingtool.models import Fill as _FillRow
from tradingtool.models import Order as _OrderRow
from tradingtool.models import Signal as _SignalRow

logger = logging.getLogger(__name__)

_TWIN_SUFFIX = "_paper_twin"
_DRIFT_WINDOW_DAYS = 30


class DriftReport(BaseModel):
    """Per-strategy drift snapshot."""

    model_config = ConfigDict(frozen=True)

    live_strategy_name: str
    twin_strategy_name: str
    asof: date
    signal_match_pct: float
    max_fill_price_diff_bps: float
    pnl_gap_pct: float


async def compute_drift(
    *,
    session: AsyncSession,
    live_strategy_name: str,
    asof: date | None = None,
) -> DriftReport:
    """Compute drift between `live_strategy_name` and its `_paper_twin`."""
    twin_name = f"{live_strategy_name}{_TWIN_SUFFIX}"
    asof_today = asof or date.today()

    signal_match = await _compute_signal_match(
        session=session, live=live_strategy_name, twin=twin_name
    )
    fill_diff = await _compute_fill_price_diff_bps(
        session=session, live=live_strategy_name, twin=twin_name
    )
    pnl_gap = await _compute_pnl_gap(
        session=session, live=live_strategy_name, twin=twin_name, asof=asof_today
    )

    return DriftReport(
        live_strategy_name=live_strategy_name,
        twin_strategy_name=twin_name,
        asof=asof_today,
        signal_match_pct=signal_match,
        max_fill_price_diff_bps=fill_diff,
        pnl_gap_pct=pnl_gap,
    )


async def _compute_signal_match(*, session: AsyncSession, live: str, twin: str) -> float:
    """Per-asof signal-set match. Returns fraction in [0, 1]."""
    sig_stmt = select(_SignalRow).where(_SignalRow.strategy_name.in_([live, twin]))
    rows = (await session.execute(sig_stmt)).scalars().all()
    if not rows:
        return 1.0
    by_strategy_asof: dict[tuple[str, date], set[tuple[str, str, str]]] = {}
    for r in rows:
        key = (r.strategy_name, r.asof)
        sig_tuple = (
            r.ticker,
            r.signal_type,
            str(r.target) if r.target is not None else "",
        )
        by_strategy_asof.setdefault(key, set()).add(sig_tuple)

    asofs = {asof for (_, asof) in by_strategy_asof}
    if not asofs:
        return 1.0
    matches = 0
    for asof in asofs:
        live_set = by_strategy_asof.get((live, asof), set())
        twin_set = by_strategy_asof.get((twin, asof), set())
        if live_set == twin_set:
            matches += 1
    return matches / len(asofs)


async def _compute_fill_price_diff_bps(*, session: AsyncSession, live: str, twin: str) -> float:
    """Max relative fill-price diff in bps across overlapping (ticker, day) pairs."""
    stmt = (
        select(
            _OrderRow.strategy_name,
            _OrderRow.ticker,
            _FillRow.price,
            _FillRow.filled_at,
        )
        .join(_OrderRow, _OrderRow.id == _FillRow.order_id)
        .where(_OrderRow.strategy_name.in_([live, twin]))
    )
    rows = (await session.execute(stmt)).all()
    if not rows:
        return 0.0
    by_key: dict[tuple[str, str, date], list[Decimal]] = {}
    for strategy, ticker, price, filled_at in rows:
        key3: tuple[str, str, date] = (strategy, ticker, filled_at.date())
        by_key.setdefault(key3, []).append(price)
    live_keys: dict[tuple[str, date], list[Decimal]] = {
        (t, d): prices for (s, t, d), prices in by_key.items() if s == live
    }
    twin_keys: dict[tuple[str, date], list[Decimal]] = {
        (t, d): prices for (s, t, d), prices in by_key.items() if s == twin
    }
    common: set[tuple[str, date]] = set(live_keys) & set(twin_keys)
    if not common:
        return 0.0
    max_diff_bps = 0.0
    for k in common:
        live_total: Decimal = sum(live_keys[k], Decimal("0"))
        twin_total: Decimal = sum(twin_keys[k], Decimal("0"))
        live_avg = live_total / Decimal(len(live_keys[k]))
        twin_avg = twin_total / Decimal(len(twin_keys[k]))
        mean = (live_avg + twin_avg) / Decimal("2")
        if mean == 0:
            continue
        diff = abs(live_avg - twin_avg) / mean * Decimal("10000")
        max_diff_bps = max(max_diff_bps, float(diff))
    return max_diff_bps


async def _compute_pnl_gap(
    *,
    session: AsyncSession,
    live: str,
    twin: str,
    asof: date,
) -> float:
    """(live - twin) / abs(twin) over the latest 30-day window."""
    window_start = asof - timedelta(days=_DRIFT_WINDOW_DAYS)
    pnl_stmt = (
        select(_SnapRow.strategy_name, _SnapRow.pnl_cumulative)
        .where(_SnapRow.strategy_name.in_([live, twin]))
        .where(_SnapRow.asof >= window_start)
        .where(_SnapRow.asof <= asof)
        .order_by(_SnapRow.asof.desc())
    )
    rows = (await session.execute(pnl_stmt)).all()
    if not rows:
        return 0.0
    latest_by_strategy: dict[str, Decimal] = {}
    for strategy, pnl in rows:
        if strategy not in latest_by_strategy:
            latest_by_strategy[strategy] = pnl
    live_pnl = latest_by_strategy.get(live)
    twin_pnl = latest_by_strategy.get(twin)
    if live_pnl is None or twin_pnl is None:
        return 0.0
    if twin_pnl == 0:
        return float(live_pnl)
    return float((live_pnl - twin_pnl) / abs(twin_pnl))
