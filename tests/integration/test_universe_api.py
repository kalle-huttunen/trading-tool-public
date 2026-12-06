"""End-to-end /universe API tests.

Covers:
- GET /universe/{market} — extended schema with used_by, allow_remove
- POST /universe/{market}/tickers — happy + 422 (not found) + 409 (dup)
- DELETE /universe/{market}/tickers/{ticker} — happy + 409 (conflict) + 404
- GET /universe/{market}/history — pagination + clamp
"""

from __future__ import annotations

from collections.abc import AsyncIterator, Callable
from unittest.mock import AsyncMock

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from tradingtool.clients.brokers.base import BrokerAsset
from tradingtool.db import get_session_dep
from tradingtool.main import app
from tradingtool.models import Market, MarketUniverse, MarketUniverseHistory
from tradingtool.services import market_universe_service as svc
from tradingtool.settings import get_settings

pytestmark = pytest.mark.integration


def _with(session: AsyncSession) -> Callable[[], AsyncIterator[AsyncSession]]:
    async def _override() -> AsyncIterator[AsyncSession]:
        yield session

    return _override


def _fake_broker(asset: BrokerAsset | None) -> AsyncMock:
    broker = AsyncMock()
    broker.get_asset = AsyncMock(return_value=asset)
    broker.close = AsyncMock()
    return broker


async def _client() -> AsyncClient:
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://test")


def _seed_us_market(db_session: AsyncSession) -> None:
    db_session.add(
        Market(
            code="US",
            timezone="America/New_York",
            currency="USD",
            calendar="NYSE",
            broker_binding="alpaca",
        )
    )


async def _cleanup_test_state() -> None:
    """Delete rows that test endpoints commit, so they don't leak.

    Mirrors tests/integration/test_realtime_publishers.py::_cleanup_publisher_test_state.
    """
    eng = create_async_engine(
        get_settings().test_database_url,
        echo=False,
        pool_pre_ping=True,
    )
    try:
        sm = async_sessionmaker(eng, expire_on_commit=False)
        async with sm() as s:
            await s.execute(delete(MarketUniverseHistory))
            await s.execute(delete(MarketUniverse))
            await s.execute(delete(Market).where(Market.code == "US"))
            await s.commit()
    finally:
        await eng.dispose()


@pytest.mark.asyncio
async def test_get_universe_extended_schema(db_session: AsyncSession) -> None:
    """GET returns used_by and allow_remove populated from the strategy registry."""
    _seed_us_market(db_session)
    await svc.seed_from_strategies(db_session)
    await db_session.flush()

    app.dependency_overrides[get_session_dep] = _with(db_session)
    try:
        async with await _client() as c:
            resp = await c.get("/universe/US")
    finally:
        app.dependency_overrides.pop(get_session_dep, None)
    assert resp.status_code == 200, resp.text
    body = resp.json()
    by_ticker = {t["ticker"]: t for t in body["tickers"]}
    assert "SPY" in by_ticker
    assert "dual_momentum_weekly" in by_ticker["SPY"]["used_by"]
    assert by_ticker["SPY"]["allow_remove"] is False


@pytest.mark.asyncio
async def test_post_ticker_happy_path(
    db_session: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A ticker not used by any strategy should add cleanly."""
    _seed_us_market(db_session)
    await db_session.flush()

    asset = BrokerAsset(
        symbol="VOO",
        asset_class="us_equity",
        exchange="ARCA",
        status="active",
        tradable=True,
    )
    fake = _fake_broker(asset)
    from tradingtool.api import system as system_api

    monkeypatch.setattr(system_api, "_make_broker", lambda: fake)

    app.dependency_overrides[get_session_dep] = _with(db_session)
    try:
        async with await _client() as c:
            resp = await c.post(
                "/universe/US/tickers",
                json={"ticker": "VOO", "changed_by": "kalle", "reason": "test add"},
            )
    finally:
        app.dependency_overrides.pop(get_session_dep, None)
        await _cleanup_test_state()
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["ticker"]["ticker"] == "VOO"
    assert body["history_entry"]["action"] == "add"
    assert body["history_entry"]["changed_by"] == "kalle"


@pytest.mark.asyncio
async def test_post_ticker_not_found_returns_422(
    db_session: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    _seed_us_market(db_session)
    await db_session.flush()

    fake = _fake_broker(None)
    from tradingtool.api import system as system_api

    monkeypatch.setattr(system_api, "_make_broker", lambda: fake)

    app.dependency_overrides[get_session_dep] = _with(db_session)
    try:
        async with await _client() as c:
            resp = await c.post(
                "/universe/US/tickers",
                json={"ticker": "ZZZZ", "changed_by": "kalle", "reason": "typo"},
            )
    finally:
        app.dependency_overrides.pop(get_session_dep, None)
    assert resp.status_code == 422
    assert "ticker_not_found" in resp.json()["detail"]


@pytest.mark.asyncio
async def test_post_ticker_duplicate_returns_409(
    db_session: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    _seed_us_market(db_session)
    await svc.add_ticker(
        db_session,
        market_code="US",
        ticker="VOO",
        changed_by="setup",
        reason="setup",
        broker=None,
        skip_broker_probe=True,
    )
    await db_session.flush()

    asset = BrokerAsset(
        symbol="VOO",
        asset_class="us_equity",
        exchange="ARCA",
        status="active",
        tradable=True,
    )
    fake = _fake_broker(asset)
    from tradingtool.api import system as system_api

    monkeypatch.setattr(system_api, "_make_broker", lambda: fake)

    app.dependency_overrides[get_session_dep] = _with(db_session)
    try:
        async with await _client() as c:
            resp = await c.post(
                "/universe/US/tickers",
                json={"ticker": "VOO", "changed_by": "kalle", "reason": "dup"},
            )
    finally:
        app.dependency_overrides.pop(get_session_dep, None)
    assert resp.status_code == 409


@pytest.mark.asyncio
async def test_delete_ticker_conflict_returns_409_with_strategies(
    db_session: AsyncSession,
) -> None:
    """SPY is referenced by dual_momentum_weekly; remove should 409."""
    _seed_us_market(db_session)
    await svc.seed_from_strategies(db_session)
    await db_session.flush()

    app.dependency_overrides[get_session_dep] = _with(db_session)
    try:
        async with await _client() as c:
            resp = await c.request(
                "DELETE",
                "/universe/US/tickers/SPY",
                json={"changed_by": "kalle", "reason": "test conflict"},
            )
    finally:
        app.dependency_overrides.pop(get_session_dep, None)
    assert resp.status_code == 409
    body = resp.json()
    # FastAPI wraps the dict in detail
    detail = body["detail"]
    assert "dual_momentum_weekly" in detail["conflicting_strategies"]


@pytest.mark.asyncio
async def test_delete_ticker_orphan_succeeds(
    db_session: AsyncSession,
) -> None:
    """Insert a ticker that no strategy references, then remove it."""
    _seed_us_market(db_session)
    await svc.add_ticker(
        db_session,
        market_code="US",
        ticker="VOO",
        changed_by="setup",
        reason="setup orphan",
        broker=None,
        skip_broker_probe=True,
    )
    await db_session.flush()

    app.dependency_overrides[get_session_dep] = _with(db_session)
    try:
        async with await _client() as c:
            resp = await c.request(
                "DELETE",
                "/universe/US/tickers/VOO",
                json={"changed_by": "kalle", "reason": "orphan remove"},
            )
    finally:
        app.dependency_overrides.pop(get_session_dep, None)
        await _cleanup_test_state()
    assert resp.status_code == 200
    assert resp.json()["ticker_removed"] == "VOO"


@pytest.mark.asyncio
async def test_delete_ticker_not_in_universe_returns_404(
    db_session: AsyncSession,
) -> None:
    _seed_us_market(db_session)
    await db_session.flush()

    app.dependency_overrides[get_session_dep] = _with(db_session)
    try:
        async with await _client() as c:
            resp = await c.request(
                "DELETE",
                "/universe/US/tickers/NEVERSEEN",
                json={"changed_by": "kalle", "reason": "test 404"},
            )
    finally:
        app.dependency_overrides.pop(get_session_dep, None)
    assert resp.status_code == 404


@pytest.mark.asyncio
async def test_get_history_newest_first_and_clamps_limit(
    db_session: AsyncSession,
) -> None:
    _seed_us_market(db_session)
    # Add then remove a ticker to produce 2 history rows
    await svc.add_ticker(
        db_session,
        market_code="US",
        ticker="VOO",
        changed_by="setup",
        reason="add for history test",
        broker=None,
        skip_broker_probe=True,
    )
    await svc.remove_ticker(
        db_session,
        market_code="US",
        ticker="VOO",
        changed_by="setup",
        reason="remove for history test",
    )
    await db_session.flush()

    app.dependency_overrides[get_session_dep] = _with(db_session)
    try:
        async with await _client() as c:
            resp = await c.get("/universe/US/history?limit=500")
    finally:
        app.dependency_overrides.pop(get_session_dep, None)
    assert resp.status_code == 200
    entries = resp.json()["entries"]
    assert len(entries) <= 200  # clamped
    assert len(entries) >= 2
    # newest first
    assert entries[0]["id"] > entries[1]["id"]
