"""End-to-end /strategies/* read endpoints against a seeded DB."""

from __future__ import annotations

from collections.abc import AsyncIterator, Callable
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from tradingtool.db import get_session_dep
from tradingtool.main import app
from tradingtool.models import DailySnapshot as _SnapRow
from tradingtool.models import Market as _MarketRow
from tradingtool.models import Position as _PositionRow
from tradingtool.models import Strategy as _StrategyRow


async def _seed(session: AsyncSession) -> date:
    # /strategies/{name}/equity reads a 90-day window ending at
    # datetime.now(UTC), so the snapshots are seeded relative to that clock.
    today = datetime.now(UTC).date()
    session.add(
        _MarketRow(
            code="US",
            currency="USD",
            calendar="NYSE",
            timezone="America/New_York",
            broker_binding="alpaca",
        )
    )
    session.add(
        _StrategyRow(
            name="alpha",
            markets=["US"],
            mode="live",
            status="enabled",
            capital_allocated=Decimal("10000"),
            capital_currency="EUR",
            config={"foo": "bar"},
            promotion_criteria={"min_paper_days": 30},
        )
    )
    session.add(
        _StrategyRow(
            name="alpha_paper_twin",
            markets=["US"],
            mode="paper",
            status="enabled",
            capital_allocated=Decimal("10000"),
            capital_currency="EUR",
            config={},
            promotion_criteria={},
        )
    )
    await session.flush()
    for d, eq, pnl_day in [
        (today - timedelta(days=1), "10000", "0"),
        (today, "10300", "300"),
    ]:
        session.add(
            _SnapRow(
                strategy_name="alpha",
                market_code="US",
                mode="live",
                asof=d,
                equity=Decimal(eq),
                cash=Decimal("0"),
                pnl_day=Decimal(pnl_day),
                pnl_cumulative=Decimal("0"),
                drawdown=Decimal("0"),
                positions_snapshot={},
            )
        )
    session.add(
        _PositionRow(
            strategy_name="alpha",
            market_code="US",
            mode="live",
            ticker="SPY",
            qty=Decimal("10"),
            avg_cost=Decimal("400"),
            last_price=Decimal("450"),
            market_value=Decimal("4500"),
            currency="USD",
        )
    )
    await session.flush()
    return today


def _with(db_session: AsyncSession) -> Callable[[], AsyncIterator[AsyncSession]]:
    async def _override() -> AsyncIterator[AsyncSession]:
        yield db_session

    return _override


@pytest.mark.integration
async def test_strategies_list(db_session: AsyncSession) -> None:
    await _seed(db_session)
    app.dependency_overrides[get_session_dep] = _with(db_session)
    try:
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            r = await client.get("/strategies")
    finally:
        app.dependency_overrides.pop(get_session_dep, None)
    assert r.status_code == 200
    body = r.json()
    by_name = {item["name"]: item for item in body}
    assert {"alpha", "alpha_paper_twin"} <= set(by_name)
    alpha = by_name["alpha"]
    assert alpha["mode"] == "live"
    assert Decimal(alpha["equity"]) == Decimal("10300")
    assert Decimal(alpha["pnl_today"]) == Decimal("300")


@pytest.mark.integration
async def test_strategy_detail_404_when_missing(db_session: AsyncSession) -> None:
    app.dependency_overrides[get_session_dep] = _with(db_session)
    try:
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            r = await client.get("/strategies/ghost")
    finally:
        app.dependency_overrides.pop(get_session_dep, None)
    assert r.status_code == 404


@pytest.mark.integration
async def test_strategy_detail_returns_config_and_criteria(
    db_session: AsyncSession,
) -> None:
    await _seed(db_session)
    app.dependency_overrides[get_session_dep] = _with(db_session)
    try:
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            r = await client.get("/strategies/alpha")
    finally:
        app.dependency_overrides.pop(get_session_dep, None)
    assert r.status_code == 200
    body = r.json()
    assert body["config"] == {"foo": "bar"}
    assert body["promotion_criteria"] == {"min_paper_days": 30}


@pytest.mark.integration
async def test_strategy_equity_overlay(db_session: AsyncSession) -> None:
    await _seed(db_session)
    app.dependency_overrides[get_session_dep] = _with(db_session)
    try:
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            r = await client.get("/strategies/alpha/equity")
    finally:
        app.dependency_overrides.pop(get_session_dep, None)
    assert r.status_code == 200
    body = r.json()
    assert body["mode"] == "live"
    assert len(body["live"]) == 2
    assert body["paper"] == []


@pytest.mark.integration
async def test_strategy_equity_overlay_for_paper_strategy_uses_paper_series(
    db_session: AsyncSession,
) -> None:
    today = await _seed(db_session)
    db_session.add(
        _SnapRow(
            strategy_name="alpha_paper_twin",
            market_code="US",
            mode="paper",
            asof=today,
            equity=Decimal("10100"),
            cash=Decimal("100"),
            pnl_day=Decimal("100"),
            pnl_cumulative=Decimal("100"),
            drawdown=Decimal("0"),
            positions_snapshot={},
        )
    )
    await db_session.flush()
    app.dependency_overrides[get_session_dep] = _with(db_session)
    try:
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            r = await client.get("/strategies/alpha_paper_twin/equity")
    finally:
        app.dependency_overrides.pop(get_session_dep, None)
    assert r.status_code == 200
    body = r.json()
    assert body["mode"] == "paper"
    assert body["live"] == []
    assert len(body["paper"]) == 1


@pytest.mark.integration
async def test_strategy_drift_endpoint_returns_live_report(
    db_session: AsyncSession,
) -> None:
    await _seed(db_session)
    app.dependency_overrides[get_session_dep] = _with(db_session)
    try:
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            r = await client.get("/strategies/alpha/drift")
    finally:
        app.dependency_overrides.pop(get_session_dep, None)
    assert r.status_code == 200
    body = r.json()
    assert body["live_strategy_name"] == "alpha"
    assert body["twin_strategy_name"] == "alpha_paper_twin"
    assert "signal_match_pct" in body


@pytest.mark.integration
async def test_strategy_positions(db_session: AsyncSession) -> None:
    await _seed(db_session)
    app.dependency_overrides[get_session_dep] = _with(db_session)
    try:
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            r = await client.get("/strategies/alpha/positions")
    finally:
        app.dependency_overrides.pop(get_session_dep, None)
    assert r.status_code == 200
    body = r.json()
    assert len(body) == 1
    assert body[0]["ticker"] == "SPY"
    assert Decimal(body[0]["qty"]) == Decimal("10")


@pytest.mark.integration
async def test_strategy_activity_empty_when_no_signals(
    db_session: AsyncSession,
) -> None:
    await _seed(db_session)
    app.dependency_overrides[get_session_dep] = _with(db_session)
    try:
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            r = await client.get("/strategies/alpha/activity")
    finally:
        app.dependency_overrides.pop(get_session_dep, None)
    assert r.status_code == 200
    assert r.json() == []
