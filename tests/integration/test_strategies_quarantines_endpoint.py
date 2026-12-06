"""GET /strategies/{name}/quarantines — contract test."""

from __future__ import annotations

from collections.abc import AsyncIterator, Callable
from datetime import UTC, datetime, timedelta

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from tradingtool.db import get_session_dep
from tradingtool.main import app
from tradingtool.models import Strategy
from tradingtool.services.quarantine_service import quarantine_ticker

pytestmark = pytest.mark.integration


def _with(session: AsyncSession) -> Callable[[], AsyncIterator[AsyncSession]]:
    """Override get_session_dep with the given session."""

    async def _override() -> AsyncIterator[AsyncSession]:
        yield session

    return _override


async def test_quarantines_endpoint_returns_active_rows(
    db_session: AsyncSession,
) -> None:
    """Verify active quarantines are returned sorted by soonest expiry."""
    s = Strategy(
        name="s_api",
        markets=["US"],
        mode="paper",
        status="enabled",
        capital_allocated=10000,
        capital_currency="USD",
    )
    db_session.add(s)
    await db_session.flush()
    now = datetime.now(UTC)
    await quarantine_ticker(
        db_session,
        strategy_name="s_api",
        ticker="TLT",
        expires_at=now + timedelta(hours=2),
        source="news",
        reason="x",
    )
    await quarantine_ticker(
        db_session,
        strategy_name="s_api",
        ticker="IEF",
        expires_at=now + timedelta(hours=8),
        source="news",
        reason="y",
    )
    await db_session.flush()  # NOT commit()

    app.dependency_overrides[get_session_dep] = _with(db_session)
    try:
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            resp = await client.get("/strategies/s_api/quarantines")
    finally:
        app.dependency_overrides.pop(get_session_dep, None)

    assert resp.status_code == 200
    body = resp.json()
    assert "items" in body
    tickers = [item["ticker"] for item in body["items"]]
    # Soonest-expiry first.
    assert tickers == ["TLT", "IEF"]
    item = body["items"][0]
    assert item["strategy_name"] == "s_api"
    assert item["source"] == "news"
    assert item["reason"] == "x"


async def test_quarantines_endpoint_returns_empty_for_unknown_strategy(
    db_session: AsyncSession,
) -> None:
    """Verify unknown strategy returns empty list."""
    app.dependency_overrides[get_session_dep] = _with(db_session)
    try:
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            resp = await client.get("/strategies/never_existed/quarantines")
    finally:
        app.dependency_overrides.pop(get_session_dep, None)

    # The strategy doesn't have to exist for an empty list — quarantines
    # are independent of the strategies row beyond the FK on insert.
    assert resp.status_code == 200
    assert resp.json() == {"items": []}


async def test_quarantines_endpoint_filters_expired(
    db_session: AsyncSession,
) -> None:
    """Verify expired quarantines are not returned."""
    s = Strategy(
        name="s_api2",
        markets=["US"],
        mode="paper",
        status="enabled",
        capital_allocated=10000,
        capital_currency="USD",
    )
    db_session.add(s)
    await db_session.flush()
    now = datetime.now(UTC)
    await quarantine_ticker(
        db_session,
        strategy_name="s_api2",
        ticker="EXPIRED",
        expires_at=now - timedelta(hours=1),
        source="news",
        reason="old",
    )
    await db_session.flush()  # NOT commit()

    app.dependency_overrides[get_session_dep] = _with(db_session)
    try:
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            resp = await client.get("/strategies/s_api2/quarantines")
    finally:
        app.dependency_overrides.pop(get_session_dep, None)

    assert resp.status_code == 200
    assert resp.json() == {"items": []}
