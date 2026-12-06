"""End-to-end seam tests: a setting written via the service is visible
to the pre-trade gate without a restart."""

from __future__ import annotations

from unittest.mock import AsyncMock

import pytest

from tradingtool.services import runtime_settings_service as svc
from tradingtool.services.execution_engine import (
    PreTradeContext,
    RejectionReason,
    check_pre_trade,
)
from tradingtool.settings import get_settings

pytestmark = pytest.mark.integration


def _ctx(*, mode: str = "live", live_count: int = 0) -> PreTradeContext:
    return PreTradeContext(
        strategy_name="test",
        strategy_mode=mode,
        strategy_status="enabled",
        live_strategy_count=live_count,
    )


@pytest.mark.asyncio
async def test_pre_trade_gate_uses_db_value_for_live_trading_enabled(
    db_session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    broker = AsyncMock()
    broker.is_market_open = AsyncMock(return_value=True)

    # Pin the env-cache to a known False so the env-fallback branch is
    # deterministic even if .env / other tests have altered it. monkeypatch
    # restores the original on teardown — no cross-test pollution.
    settings = get_settings()
    monkeypatch.setattr(settings, "live_trading_enabled", False)

    # With no DB row, the service falls back to settings.live_trading_enabled
    # (now False), and the gate rejects.
    rej = await check_pre_trade(
        ctx=_ctx(mode="live"),
        settings=settings,
        broker=broker,
        session=db_session,
    )
    assert rej == RejectionReason.GATE_LIVE_TRADING_DISABLED

    # Write true via the service — gate now allows live (the DB row wins over
    # the env-cache fallback).
    await svc.set_setting(
        db_session,
        key="live_trading_enabled",
        value=True,
        changed_by="t",
        reason="enable",
    )
    rej = await check_pre_trade(
        ctx=_ctx(mode="live"),
        settings=settings,
        broker=broker,
        session=db_session,
    )
    assert rej is None  # Or the next gate downstream; the kill switch is the
    # only later live-mode gate before market-open check, and is not engaged.


@pytest.mark.asyncio
async def test_pre_trade_gate_uses_db_value_for_max_live_strategies(
    db_session,
) -> None:
    broker = AsyncMock()
    broker.is_market_open = AsyncMock(return_value=True)
    # Session-aware path reads through runtime_settings_service — the passed
    # `settings` object's live_trading_enabled is irrelevant. Owning the gate
    # via the DB rows below avoids any reliance on the env-cache.
    settings = get_settings()

    # Set live_trading_enabled=True and cap=3 in DB so we own both values.
    await svc.set_setting(
        db_session,
        key="live_trading_enabled",
        value=True,
        changed_by="t",
        reason="enable",
    )
    await svc.set_setting(
        db_session,
        key="system_max_live_strategies",
        value=3,
        changed_by="t",
        reason="set baseline cap",
    )
    # live_count=4 > cap=3 → blocked.
    rej = await check_pre_trade(
        ctx=_ctx(mode="live", live_count=4),
        settings=settings,
        broker=broker,
        session=db_session,
    )
    assert rej == RejectionReason.GATE_SYSTEM_LIVE_STRATEGY_LIMIT

    # Raise the cap via the service to 10 — the same context now passes.
    await svc.set_setting(
        db_session,
        key="system_max_live_strategies",
        value=10,
        changed_by="t",
        reason="raise",
    )
    rej = await check_pre_trade(
        ctx=_ctx(mode="live", live_count=4),
        settings=settings,
        broker=broker,
        session=db_session,
    )
    assert rej is None


@pytest.mark.asyncio
async def test_health_endpoint_reflects_db_live_trading_enabled(
    db_session,
) -> None:
    """The /health endpoint shows the effective value, so operators can verify
    a flip without restarting the service."""
    from collections.abc import AsyncIterator, Callable

    from httpx import ASGITransport, AsyncClient
    from sqlalchemy.ext.asyncio import AsyncSession

    from tradingtool.db import get_session_dep
    from tradingtool.main import app

    def _with(session: AsyncSession) -> Callable[[], AsyncIterator[AsyncSession]]:
        async def _override() -> AsyncIterator[AsyncSession]:
            yield session

        return _override

    # Service write to flip the flag.
    await svc.set_setting(
        db_session,
        key="live_trading_enabled",
        value=True,
        changed_by="t",
        reason="enable",
    )
    await db_session.flush()

    app.dependency_overrides[get_session_dep] = _with(db_session)
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://test",
        ) as c:
            resp = await c.get("/health")
    finally:
        app.dependency_overrides.pop(get_session_dep, None)
    assert resp.status_code == 200
    assert resp.json()["live_trading_enabled"] is True
