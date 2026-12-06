"""Pre-trade gate consults system_settings.live_kill_engaged."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from tradingtool.services import runtime_settings_service as _rss
from tradingtool.services.execution_engine import (
    PreTradeContext,
    RejectionReason,
    check_pre_trade,
)
from tradingtool.services.system_kill_switch import engage_live_kill_switch
from tradingtool.settings import Settings


@dataclass
class _DummyBroker:
    name: str = "dummy"
    mode: Literal["paper", "live"] = "live"

    async def is_market_open(self) -> bool:
        return True


def _settings() -> Settings:
    return Settings(
        postgres_user="u",
        postgres_password="p",
        postgres_db="db",
        live_trading_enabled=True,
        system_max_live_strategies=3,
    )


@pytest.mark.integration
async def test_live_kill_engaged_rejects_live_orders(db_session: AsyncSession) -> None:
    # When session is provided, the pre-trade gate reads live_trading_enabled
    # through runtime_settings_service (not the passed-in Settings). Write
    # true so this test exercises the kill-switch branch, not the disabled-
    # trading branch.
    await _rss.set_setting(
        db_session,
        key="live_trading_enabled",
        value=True,
        changed_by="test",
        reason="enable for kill-switch test",
    )
    await engage_live_kill_switch(session=db_session, reason="test")
    await db_session.flush()
    ctx = PreTradeContext(
        strategy_name="x",
        strategy_mode="live",
        strategy_status="enabled",
        live_strategy_count=1,
    )
    result = await check_pre_trade(
        ctx=ctx,
        broker=_DummyBroker(),  # type: ignore[arg-type]
        settings=_settings(),
        session=db_session,
    )
    assert result == RejectionReason.GATE_SYSTEM_LIVE_KILL


@pytest.mark.integration
async def test_kill_engaged_does_not_affect_paper(db_session: AsyncSession) -> None:
    await engage_live_kill_switch(session=db_session, reason="test")
    await db_session.flush()
    ctx = PreTradeContext(
        strategy_name="x",
        strategy_mode="paper",
        strategy_status="enabled",
        live_strategy_count=0,
    )
    result = await check_pre_trade(
        ctx=ctx,
        broker=_DummyBroker(mode="paper"),  # type: ignore[arg-type]
        settings=_settings(),
        session=db_session,
    )
    assert result is None


@pytest.mark.integration
async def test_kill_disengaged_lets_live_orders_through(db_session: AsyncSession) -> None:
    # Session is provided, so the pre-trade gate reads live_trading_enabled
    # through runtime_settings_service. Write true so the pass-through path
    # is the one being exercised.
    await _rss.set_setting(
        db_session,
        key="live_trading_enabled",
        value=True,
        changed_by="test",
        reason="enable for pass-through test",
    )
    ctx = PreTradeContext(
        strategy_name="x",
        strategy_mode="live",
        strategy_status="enabled",
        live_strategy_count=1,
    )
    result = await check_pre_trade(
        ctx=ctx,
        broker=_DummyBroker(),  # type: ignore[arg-type]
        settings=_settings(),
        session=db_session,
    )
    assert result is None
