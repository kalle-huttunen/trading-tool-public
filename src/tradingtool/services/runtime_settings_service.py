"""Runtime-settable system settings.

For the two kill-switch keys (`live_trading_enabled` and
`system_max_live_strategies`), reads consult `system_settings` with a
PK lookup and fall back to the cached Pydantic Settings value when no
row exists yet. Writes UPSERT system_settings and INSERT a history row
inside a single transaction.

Env vars in `.env` define the bootstrap default; the first write
through `set_setting` promotes `system_settings` to the source of
truth for that key. There is no in-process cache and no TTL — every
read is a single PK lookup, which is below noise on the pre-trade
gate.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from tradingtool.models import SystemSetting as _SettingRow
from tradingtool.models import SystemSettingHistory as _HistoryRow
from tradingtool.settings import get_settings

logger = logging.getLogger(__name__)

LIVE_TRADING_ENABLED_KEY = "live_trading_enabled"
MAX_LIVE_STRATEGIES_KEY = "system_max_live_strategies"
LIVE_KILL_ENGAGED_KEY = "live_kill_engaged"

WRITABLE_KEYS: frozenset[str] = frozenset(
    {LIVE_TRADING_ENABLED_KEY, MAX_LIVE_STRATEGIES_KEY, LIVE_KILL_ENGAGED_KEY}
)


@dataclass(frozen=True)
class SettingChange:
    setting: _SettingRow
    history_entry: _HistoryRow


def _unwrap_bool(value: dict[str, Any]) -> bool:
    return bool(value["enabled"])


def _unwrap_int(value: dict[str, Any]) -> int:
    return int(value["max"])


def _wrap_value(key: str, value: Any) -> dict[str, Any]:
    if key == LIVE_TRADING_ENABLED_KEY:
        return {"enabled": bool(value)}
    if key == LIVE_KILL_ENGAGED_KEY:
        return {"engaged": bool(value)}
    if key == MAX_LIVE_STRATEGIES_KEY:
        return {"max": int(value)}
    raise ValueError(f"not_writable: {key}")


def _validate_value_type(key: str, value: Any) -> None:
    if key in (LIVE_TRADING_ENABLED_KEY, LIVE_KILL_ENGAGED_KEY):
        if not isinstance(value, bool):
            raise TypeError(f"{key} requires bool, got {type(value).__name__}")
        return
    if key == MAX_LIVE_STRATEGIES_KEY:
        if isinstance(value, bool) or not isinstance(value, int):
            raise TypeError(f"{key} requires int, got {type(value).__name__}")
        if value < 1:
            raise ValueError(f"{key} must be >= 1, got {value}")
        return
    raise ValueError(f"not_writable: {key}")


async def _get_row(session: AsyncSession, key: str) -> _SettingRow | None:
    return (
        await session.execute(select(_SettingRow).where(_SettingRow.key == key))
    ).scalar_one_or_none()


async def get_live_trading_enabled(session: AsyncSession) -> bool:
    row = await _get_row(session, LIVE_TRADING_ENABLED_KEY)
    if row is None:
        return get_settings().live_trading_enabled
    return _unwrap_bool(row.value)


async def get_max_live_strategies(session: AsyncSession) -> int:
    row = await _get_row(session, MAX_LIVE_STRATEGIES_KEY)
    if row is None:
        return get_settings().system_max_live_strategies
    return _unwrap_int(row.value)


async def get_live_kill_engaged(session: AsyncSession) -> bool:
    row = await _get_row(session, LIVE_KILL_ENGAGED_KEY)
    if row is None:
        return False
    return bool(row.value.get("engaged", False))


async def get_live_kill_reason(session: AsyncSession) -> str | None:
    row = await _get_row(session, LIVE_KILL_ENGAGED_KEY)
    if row is None or not row.value.get("engaged", False):
        return None
    reason = row.value.get("reason")
    return str(reason) if reason else None


async def get_effective_source(session: AsyncSession, key: str) -> str:
    """'system_settings' if a row exists for a writable key, else 'env'.
    Always 'env' for non-writable keys."""
    if key not in WRITABLE_KEYS:
        return "env"
    row = await _get_row(session, key)
    return "system_settings" if row is not None else "env"


async def get_row_metadata(session: AsyncSession, key: str) -> tuple[str | None, datetime | None]:
    """Return (updated_by, updated_at) for a writable key, or (None, None) if no row exists."""
    if key not in WRITABLE_KEYS:
        return None, None
    row = await _get_row(session, key)
    if row is None:
        return None, None
    return row.updated_by, row.updated_at


async def set_setting(
    session: AsyncSession,
    *,
    key: str,
    value: Any,
    changed_by: str,
    reason: str,
) -> SettingChange:
    """Atomic write: UPSERT system_settings + INSERT system_settings_history.

    Caller is responsible for committing the session. The two writes share
    the session's transaction; the caller's commit or rollback decides both.
    """
    if key not in WRITABLE_KEYS:
        raise ValueError(f"not_writable: {key}")
    if not (1 <= len(changed_by) <= 128):
        raise ValueError("changed_by must be 1..128 chars")
    if not (1 <= len(reason) <= 1024):
        raise ValueError("reason must be 1..1024 chars")
    _validate_value_type(key, value)

    new_value = _wrap_value(key, value)
    existing = await _get_row(session, key)
    old_value: dict[str, Any] | None = existing.value if existing else None
    now = datetime.now(UTC)

    upsert_stmt = pg_insert(_SettingRow).values(
        key=key,
        value=new_value,
        updated_by=changed_by,
        updated_at=now,
    )
    upsert_stmt = upsert_stmt.on_conflict_do_update(
        index_elements=["key"],
        set_={
            "value": upsert_stmt.excluded.value,
            "updated_at": now,
            "updated_by": changed_by,
        },
    )
    await session.execute(upsert_stmt)
    # The pg INSERT ... ON CONFLICT DO UPDATE is a Core statement; SQLAlchemy's
    # identity map is not notified of the update.  Expire the cached row so the
    # re-fetch below reflects the new value from the DB.
    if existing is not None:
        session.expire(existing)

    history = _HistoryRow(
        key=key,
        old_value=old_value,
        new_value=new_value,
        changed_by=changed_by,
        reason=reason,
        changed_at=now,
    )
    session.add(history)
    await session.flush()

    from tradingtool.services import realtime_bus as _rb

    await _rb.publish(session, "setting_changed", key=key)

    updated = await _get_row(session, key)
    if updated is None:
        raise RuntimeError(
            f"set_setting: could not re-read {key!r} after UPSERT — session state inconsistent"
        )
    logger.info(
        "settings_write key=%s old=%s new=%s changed_by=%s",
        key,
        old_value,
        new_value,
        changed_by,
    )
    return SettingChange(setting=updated, history_entry=history)
