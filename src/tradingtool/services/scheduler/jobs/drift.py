"""drift_check_job — scheduled drift monitor + per-strategy auto-halt."""

from __future__ import annotations

import contextlib
import logging
from datetime import UTC, date, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from tradingtool.db import get_session
from tradingtool.models import Strategy as _StrategyRow
from tradingtool.services.drift_monitor import compute_drift
from tradingtool.strategies import resolve_strategy_class
from tradingtool.strategies.base import DriftThresholds

logger = logging.getLogger(__name__)

_FALLBACK = DriftThresholds()


async def drift_check_job(
    *,
    session: AsyncSession | None = None,
    asof: date | None = None,
) -> int:
    """Check drift for every live strategy. Returns number halted."""
    asof_today = asof or datetime.now(UTC).date()
    if session is not None:
        return await _run(session=session, asof=asof_today)
    async with get_session() as new_session:
        n = await _run(session=new_session, asof=asof_today)
        await new_session.commit()
        return n


def _thresholds_for(name: str) -> DriftThresholds:
    """Return per-strategy thresholds, falling back to defaults if the class
    can't be resolved (e.g., DB row points to a no-longer-registered strategy).
    """
    with contextlib.suppress(KeyError):
        cls = resolve_strategy_class(name)
        return cls.drift_thresholds
    return _FALLBACK


async def _run(*, session: AsyncSession, asof: date) -> int:
    live_stmt = select(_StrategyRow).where(_StrategyRow.mode == "live")
    live_strategies = (await session.execute(live_stmt)).scalars().all()
    halted = 0
    for live in live_strategies:
        report = await compute_drift(session=session, live_strategy_name=live.name, asof=asof)
        thresholds = _thresholds_for(live.name)
        if (
            report.signal_match_pct < thresholds.min_signal_match
            or abs(report.pnl_gap_pct) > thresholds.max_pnl_gap_pct
        ):
            live.status = "halted"
            from tradingtool.services.strategies_service import record_halt_reason

            await record_halt_reason(
                session,
                strategy_name=live.name,
                reason=(
                    f"drift auto-halt (signal_match={report.signal_match_pct:.1%}, "
                    f"pnl_gap={report.pnl_gap_pct:.1%})"
                ),
                by="drift_monitor",
            )
            await session.flush()
            from tradingtool.services import realtime_bus as _rb

            await _rb.publish(session, "strategy_halted", key=live.name)
            halted += 1
            logger.warning(
                "drift_check_auto_halt strategy=%s "
                "signal_match=%.4f pnl_gap=%.4f fill_diff_bps=%.2f",
                live.name,
                report.signal_match_pct,
                report.pnl_gap_pct,
                report.max_fill_price_diff_bps,
            )
        else:
            logger.info(
                "drift_check_ok strategy=%s signal_match=%.4f pnl_gap=%.4f fill_diff_bps=%.2f",
                live.name,
                report.signal_match_pct,
                report.pnl_gap_pct,
                report.max_fill_price_diff_bps,
            )
    return halted
