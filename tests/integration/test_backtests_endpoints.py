"""/backtests/* — list + detail + 404."""

from __future__ import annotations

from collections.abc import AsyncIterator, Callable
from datetime import date
from decimal import Decimal

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from tradingtool.db import get_session_dep
from tradingtool.main import app
from tradingtool.models import BacktestRun as _RunRow


def _with(session: AsyncSession) -> Callable[[], AsyncIterator[AsyncSession]]:
    async def _override() -> AsyncIterator[AsyncSession]:
        yield session

    return _override


async def _seed(session: AsyncSession) -> int:
    row = _RunRow(
        strategy_name="dual_momentum_weekly",
        config_hash="abc123",
        start_date=date(2025, 1, 1),
        end_date=date(2025, 12, 31),
        initial_equity=Decimal("10000"),
        equity_curve={"points": []},
        summary={
            "summary": {
                "total_return": "0.18",
                "sharpe": "1.42",
                "max_drawdown": "-0.08",
            },
            "trades": [],
            "by_year": {},
        },
    )
    session.add(row)
    await session.flush()
    return row.id


@pytest.mark.integration
async def test_list_includes_seeded_row(db_session: AsyncSession) -> None:
    await _seed(db_session)
    app.dependency_overrides[get_session_dep] = _with(db_session)
    try:
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            r = await client.get("/backtests")
    finally:
        app.dependency_overrides.pop(get_session_dep, None)
    assert r.status_code == 200
    body = r.json()
    assert len(body) == 1
    assert body[0]["strategy_name"] == "dual_momentum_weekly"
    assert body[0]["sharpe"] == 1.42


@pytest.mark.integration
async def test_list_filters_by_strategy(db_session: AsyncSession) -> None:
    await _seed(db_session)
    app.dependency_overrides[get_session_dep] = _with(db_session)
    try:
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            r = await client.get("/backtests?strategy_name=other_strategy")
    finally:
        app.dependency_overrides.pop(get_session_dep, None)
    assert r.status_code == 200
    assert r.json() == []


@pytest.mark.integration
async def test_detail_returns_equity_curve_and_summary(
    db_session: AsyncSession,
) -> None:
    rid = await _seed(db_session)
    app.dependency_overrides[get_session_dep] = _with(db_session)
    try:
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            r = await client.get(f"/backtests/{rid}")
    finally:
        app.dependency_overrides.pop(get_session_dep, None)
    assert r.status_code == 200
    body = r.json()
    assert body["equity_curve"] == {"points": []}
    assert body["summary"]["summary"]["sharpe"] == "1.42"


@pytest.mark.integration
async def test_detail_404_when_missing(db_session: AsyncSession) -> None:
    app.dependency_overrides[get_session_dep] = _with(db_session)
    try:
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            r = await client.get("/backtests/9999")
    finally:
        app.dependency_overrides.pop(get_session_dep, None)
    assert r.status_code == 404


@pytest.mark.integration
async def test_run_returns_404_for_unknown_strategy(
    db_session: AsyncSession,
) -> None:
    app.dependency_overrides[get_session_dep] = _with(db_session)
    try:
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            r = await client.post(
                "/backtests",
                json={
                    "strategy_name": "ghost_strategy",
                    "start_date": "2025-01-01",
                    "end_date": "2025-12-31",
                    "initial_equity": "10000",
                },
            )
    finally:
        app.dependency_overrides.pop(get_session_dep, None)
    assert r.status_code == 404
