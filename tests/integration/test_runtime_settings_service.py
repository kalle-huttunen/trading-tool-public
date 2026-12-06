"""Integration tests for runtime_settings_service write path.

Exercises UPSERT + INSERT against a real Postgres, including:
- old_value chain (None on first write, previous dict thereafter)
- both writes share one session transaction (upsert + history row in a single flush)
- readers reflect the new value after flush within the same session
"""

from __future__ import annotations

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from tradingtool.models import SystemSettingHistory
from tradingtool.services import runtime_settings_service as svc

pytestmark = pytest.mark.integration


@pytest.mark.asyncio
async def test_first_write_records_old_value_none(db_session: AsyncSession) -> None:
    change = await svc.set_setting(
        db_session,
        key="live_trading_enabled",
        value=True,
        changed_by="kalle",
        reason="enabling for smoke test",
    )

    assert change.setting.key == "live_trading_enabled"
    assert change.setting.value == {"enabled": True}
    assert change.setting.updated_by == "kalle"
    assert change.history_entry.old_value is None
    assert change.history_entry.new_value == {"enabled": True}
    assert change.history_entry.reason == "enabling for smoke test"
    assert change.history_entry.changed_by == "kalle"


@pytest.mark.asyncio
async def test_subsequent_write_records_previous_value(db_session: AsyncSession) -> None:
    await svc.set_setting(
        db_session,
        key="system_max_live_strategies",
        value=3,
        changed_by="kalle",
        reason="initial",
    )
    change = await svc.set_setting(
        db_session,
        key="system_max_live_strategies",
        value=5,
        changed_by="kalle",
        reason="raising cap for paper-twin promotion",
    )

    assert change.setting.value == {"max": 5}
    assert change.history_entry.old_value == {"max": 3}
    assert change.history_entry.new_value == {"max": 5}


@pytest.mark.asyncio
async def test_same_value_write_records_history_entry(db_session: AsyncSession) -> None:
    await svc.set_setting(
        db_session,
        key="live_trading_enabled",
        value=True,
        changed_by="kalle",
        reason="first",
    )
    await svc.set_setting(
        db_session,
        key="live_trading_enabled",
        value=True,
        changed_by="kalle",
        reason="re-acknowledge after maintenance",
    )

    rows = (
        (
            await db_session.execute(
                select(SystemSettingHistory)
                .where(SystemSettingHistory.key == "live_trading_enabled")
                .order_by(SystemSettingHistory.id)
            )
        )
        .scalars()
        .all()
    )

    assert len(rows) == 2
    assert rows[0].old_value is None
    assert rows[0].new_value == {"enabled": True}
    assert rows[1].old_value == {"enabled": True}
    assert rows[1].new_value == {"enabled": True}
    assert rows[1].reason == "re-acknowledge after maintenance"


@pytest.mark.asyncio
async def test_readers_reflect_written_value(db_session: AsyncSession) -> None:
    # Before write — both readers fall back to env defaults.
    pre_live = await svc.get_live_trading_enabled(db_session)
    pre_cap = await svc.get_max_live_strategies(db_session)

    await svc.set_setting(
        db_session,
        key="live_trading_enabled",
        value=(not pre_live),
        changed_by="op",
        reason="flip",
    )
    await svc.set_setting(
        db_session,
        key="system_max_live_strategies",
        value=(pre_cap + 1),
        changed_by="op",
        reason="bump",
    )

    assert await svc.get_live_trading_enabled(db_session) is (not pre_live)
    assert await svc.get_max_live_strategies(db_session) == pre_cap + 1


@pytest.mark.asyncio
async def test_effective_source_flips_to_system_settings_after_write(
    db_session: AsyncSession,
) -> None:
    assert await svc.get_effective_source(db_session, "live_trading_enabled") == "env"
    await svc.set_setting(
        db_session,
        key="live_trading_enabled",
        value=True,
        changed_by="op",
        reason="enable",
    )
    assert await svc.get_effective_source(db_session, "live_trading_enabled") == "system_settings"


@pytest.mark.asyncio
async def test_set_setting_rejects_unknown_key(db_session: AsyncSession) -> None:
    with pytest.raises(ValueError, match="not_writable"):
        await svc.set_setting(
            db_session,
            key="frontend_origin",
            value="x",
            changed_by="op",
            reason="x",
        )


@pytest.mark.asyncio
async def test_set_setting_rejects_wrong_type(db_session: AsyncSession) -> None:
    with pytest.raises(TypeError, match="requires bool"):
        await svc.set_setting(
            db_session,
            key="live_trading_enabled",
            value=1,
            changed_by="op",
            reason="x",
        )
    with pytest.raises(TypeError, match="requires int"):
        await svc.set_setting(
            db_session,
            key="system_max_live_strategies",
            value="3",
            changed_by="op",
            reason="x",
        )


@pytest.mark.asyncio
async def test_set_setting_rejects_zero_or_negative_cap(
    db_session: AsyncSession,
) -> None:
    with pytest.raises(ValueError, match=">= 1"):
        await svc.set_setting(
            db_session,
            key="system_max_live_strategies",
            value=0,
            changed_by="op",
            reason="x",
        )


@pytest.mark.asyncio
async def test_set_setting_enforces_length_boundaries(
    db_session: AsyncSession,
) -> None:
    # reason: 0 chars rejected
    with pytest.raises(ValueError, match="reason"):
        await svc.set_setting(
            db_session,
            key="live_trading_enabled",
            value=True,
            changed_by="op",
            reason="",
        )
    # reason: 1025 chars rejected
    with pytest.raises(ValueError, match="reason"):
        await svc.set_setting(
            db_session,
            key="live_trading_enabled",
            value=True,
            changed_by="op",
            reason="x" * 1025,
        )
    # changed_by: 0 chars rejected
    with pytest.raises(ValueError, match="changed_by"):
        await svc.set_setting(
            db_session,
            key="live_trading_enabled",
            value=True,
            changed_by="",
            reason="x",
        )
    # changed_by: 129 chars rejected
    with pytest.raises(ValueError, match="changed_by"):
        await svc.set_setting(
            db_session,
            key="live_trading_enabled",
            value=True,
            changed_by="x" * 129,
            reason="x",
        )


@pytest.mark.asyncio
async def test_set_setting_accepts_boundary_lengths(
    db_session: AsyncSession,
) -> None:
    # 1 char reason + 1 char changed_by — should succeed
    await svc.set_setting(
        db_session,
        key="live_trading_enabled",
        value=True,
        changed_by="a",
        reason="b",
    )
    # 1024 char reason + 128 char changed_by — should succeed
    await svc.set_setting(
        db_session,
        key="live_trading_enabled",
        value=False,
        changed_by="x" * 128,
        reason="y" * 1024,
    )


@pytest.mark.asyncio
async def test_history_id_is_autoincrement_and_ordered(
    db_session: AsyncSession,
) -> None:
    c1 = await svc.set_setting(
        db_session,
        key="live_trading_enabled",
        value=True,
        changed_by="op",
        reason="first",
    )
    c2 = await svc.set_setting(
        db_session,
        key="system_max_live_strategies",
        value=4,
        changed_by="op",
        reason="second",
    )
    assert c2.history_entry.id > c1.history_entry.id
