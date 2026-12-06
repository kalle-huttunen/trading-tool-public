"""/universe, /markets, /settings."""

from __future__ import annotations

from collections.abc import AsyncIterator, Callable
from datetime import date
from decimal import Decimal

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from tradingtool.db import get_session_dep
from tradingtool.main import app
from tradingtool.models import Market as _MarketRow
from tradingtool.models import MarketDataDaily as _BarRow
from tradingtool.models import MarketUniverse as _UniverseRow


def _with(session: AsyncSession) -> Callable[[], AsyncIterator[AsyncSession]]:
    async def _override() -> AsyncIterator[AsyncSession]:
        yield session

    return _override


async def _seed(session: AsyncSession) -> None:
    session.add(
        _MarketRow(
            code="US",
            currency="USD",
            calendar="NYSE",
            timezone="America/New_York",
            broker_binding="alpaca",
        )
    )
    await session.flush()
    for d, ticker, close in [
        (date(2025, 5, 14), "SPY", "450"),
        (date(2025, 5, 15), "SPY", "451"),
        (date(2025, 5, 15), "QQQ", "390"),
    ]:
        session.add(
            _BarRow(
                market_code="US",
                ticker=ticker,
                asof=d,
                open=Decimal(close),
                high=Decimal(close),
                low=Decimal(close),
                close=Decimal(close),
                volume=Decimal("1000000"),
            )
        )
    # market_universe is now the authoritative source for GET /universe;
    # bar data alone is not sufficient — seed both tickers.
    for ticker in ("SPY", "QQQ"):
        session.add(_UniverseRow(market_code="US", ticker=ticker, created_by="test"))
    await session.flush()


@pytest.mark.integration
async def test_universe_lists_tickers_with_last_ingest(
    db_session: AsyncSession,
) -> None:
    await _seed(db_session)
    app.dependency_overrides[get_session_dep] = _with(db_session)
    try:
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            r = await client.get("/universe/US")
    finally:
        app.dependency_overrides.pop(get_session_dep, None)
    assert r.status_code == 200
    body = r.json()
    assert body["market"] == "US"
    by_ticker = {t["ticker"]: t for t in body["tickers"]}
    assert by_ticker["SPY"]["bar_count"] == 2
    assert by_ticker["QQQ"]["bar_count"] == 1


@pytest.mark.integration
async def test_universe_404_unknown_market(db_session: AsyncSession) -> None:
    app.dependency_overrides[get_session_dep] = _with(db_session)
    try:
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            r = await client.get("/universe/ZZ")
    finally:
        app.dependency_overrides.pop(get_session_dep, None)
    assert r.status_code == 404


@pytest.mark.integration
async def test_markets_returns_seeded_market(db_session: AsyncSession) -> None:
    await _seed(db_session)
    app.dependency_overrides[get_session_dep] = _with(db_session)
    try:
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            r = await client.get("/markets")
    finally:
        app.dependency_overrides.pop(get_session_dep, None)
    assert r.status_code == 200
    body = r.json()
    assert any(m["code"] == "US" for m in body)
    us = next(m for m in body if m["code"] == "US")
    assert us["last_ingest_at"] == "2025-05-15"


@pytest.mark.integration
async def test_settings_masks_secrets(db_session: AsyncSession) -> None:
    app.dependency_overrides[get_session_dep] = _with(db_session)
    try:
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            r = await client.get("/settings")
    finally:
        app.dependency_overrides.pop(get_session_dep, None)
    assert r.status_code == 200
    body = r.json()
    keys = {v["key"]: v for v in body["values"]}
    assert "live_trading_enabled" in keys
    assert keys["alpaca_api_key"]["sensitive"] is True
    assert "•••" in keys["alpaca_api_key"]["value"] or keys["alpaca_api_key"]["value"] == "(unset)"
