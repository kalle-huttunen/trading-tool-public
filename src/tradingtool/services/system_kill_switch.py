"""System-wide kill switch — aggregate live drawdown enforcement.

When total live equity drawdown breaches SYSTEM_MAX_LIVE_DRAWDOWN, the
EOD snapshot writes `system_settings.live_kill_engaged=true`. The pre-
trade gate consults this flag and refuses live orders while engaged.
"""

from __future__ import annotations

import logging
from collections.abc import Sequence
from datetime import UTC, datetime
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from tradingtool.models import DailySnapshot as _SnapRow
from tradingtool.models import Strategy as _StrategyRow
from tradingtool.models import SystemSetting as _SettingRow

logger = logging.getLogger(__name__)

LIVE_KILL_KEY = "live_kill_engaged"


def compute_aggregate_live_drawdown(*, equity_series: Sequence[float]) -> float:
    """min(equity / running_max) - 1 over the series. Returns 0 if empty."""
    if not equity_series:
        return 0.0
    running_max = float("-inf")
    min_drawdown = 0.0
    for eq in equity_series:
        running_max = max(running_max, eq)
        if running_max > 0:
            dd = (eq / running_max) - 1.0
            min_drawdown = min(min_drawdown, dd)
    return min_drawdown


async def aggregate_live_equity_by_asof(*, session: AsyncSession) -> list[float]:
    """Sum live equity per asof, ordered ascending."""
    stmt = (
        select(_SnapRow.asof, _SnapRow.equity)
        .where(_SnapRow.mode == "live")
        .order_by(_SnapRow.asof)
    )
    rows = (await session.execute(stmt)).all()
    from datetime import date as _date

    by_asof: dict[_date, Decimal] = {}
    for asof, equity in rows:
        by_asof[asof] = by_asof.get(asof, Decimal("0")) + equity
    return [float(by_asof[d]) for d in sorted(by_asof)]


async def is_live_kill_engaged(*, session: AsyncSession) -> bool:
    """Check the system_settings flag."""
    row = (
        await session.execute(select(_SettingRow).where(_SettingRow.key == LIVE_KILL_KEY))
    ).scalar_one_or_none()
    if row is None:
        return False
    return bool(row.value.get("engaged", False))


async def engage_live_kill_switch(*, session: AsyncSession, reason: str) -> None:
    """Set live_kill_engaged=true + halt every live strategy."""
    stmt = pg_insert(_SettingRow).values(
        key=LIVE_KILL_KEY,
        value={
            "engaged": True,
            "reason": reason,
            "at": datetime.now(UTC).isoformat(),
        },
        updated_by="system",
    )
    stmt = stmt.on_conflict_do_update(
        index_elements=["key"],
        set_={
            "value": stmt.excluded.value,
            "updated_at": datetime.now(UTC),
            "updated_by": "system",
        },
    )
    await session.execute(stmt)
    live_stmt = select(_StrategyRow).where(_StrategyRow.mode == "live")
    live_strategies = (await session.execute(live_stmt)).scalars().all()
    for s in live_strategies:
        s.status = "halted"
        halt_stmt = pg_insert(_SettingRow).values(
            key=f"halt_reason:{s.name}",
            value={"reason": f"system kill switch: {reason}", "by": "system"},
            updated_by="system",
        )
        halt_stmt = halt_stmt.on_conflict_do_update(
            index_elements=["key"],
            set_={
                "value": halt_stmt.excluded.value,
                "updated_at": datetime.now(UTC),
                "updated_by": "system",
            },
        )
        await session.execute(halt_stmt)
    await session.flush()
    from tradingtool.services import realtime_bus as _rb

    await _rb.publish(session, "system_kill_engaged")
    logger.error(
        "system_live_kill_engaged reason=%s halted_strategies=%d",
        reason,
        len(live_strategies),
    )
