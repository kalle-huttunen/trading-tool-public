"""POST /strategies/{name}/halt + /unhalt."""

from __future__ import annotations

from collections.abc import AsyncIterator, Callable
from decimal import Decimal

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from tradingtool.db import get_session_dep
from tradingtool.main import app
from tradingtool.models import Strategy as _StrategyRow


async def _seed(session: AsyncSession) -> None:
    session.add(
        _StrategyRow(
            name="alpha",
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


def _with(session: AsyncSession) -> Callable[[], AsyncIterator[AsyncSession]]:
    async def _override() -> AsyncIterator[AsyncSession]:
        yield session

    return _override


@pytest.mark.integration
async def test_halt_then_unhalt_roundtrip(db_session: AsyncSession) -> None:
    await _seed(db_session)
    app.dependency_overrides[get_session_dep] = _with(db_session)
    try:
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            r1 = await client.post("/strategies/alpha/halt", json={"reason": "test", "by": "ops"})
            r2 = await client.post("/strategies/alpha/unhalt", json={"by": "ops"})
    finally:
        app.dependency_overrides.pop(get_session_dep, None)
    assert r1.status_code == 204
    assert r2.status_code == 204
    row = (
        await db_session.execute(select(_StrategyRow).where(_StrategyRow.name == "alpha"))
    ).scalar_one()
    assert row.status == "enabled"


@pytest.mark.integration
async def test_halt_twice_returns_409(db_session: AsyncSession) -> None:
    await _seed(db_session)
    app.dependency_overrides[get_session_dep] = _with(db_session)
    try:
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            await client.post("/strategies/alpha/halt", json={"reason": "first", "by": "ops"})
            r2 = await client.post("/strategies/alpha/halt", json={"reason": "second", "by": "ops"})
    finally:
        app.dependency_overrides.pop(get_session_dep, None)
    assert r2.status_code == 409


@pytest.mark.integration
async def test_unhalt_on_non_halted_returns_409(db_session: AsyncSession) -> None:
    await _seed(db_session)
    app.dependency_overrides[get_session_dep] = _with(db_session)
    try:
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            r = await client.post("/strategies/alpha/unhalt", json={"by": "ops"})
    finally:
        app.dependency_overrides.pop(get_session_dep, None)
    assert r.status_code == 409


@pytest.mark.integration
async def test_halt_404_when_missing(db_session: AsyncSession) -> None:
    app.dependency_overrides[get_session_dep] = _with(db_session)
    try:
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            r = await client.post("/strategies/ghost/halt", json={"reason": "t", "by": "ops"})
    finally:
        app.dependency_overrides.pop(get_session_dep, None)
    assert r.status_code == 404
