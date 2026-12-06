"""/promotion/{candidates,log,{name}}."""

from __future__ import annotations

from collections.abc import AsyncIterator, Callable
from decimal import Decimal

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from tradingtool.db import get_session_dep
from tradingtool.main import app
from tradingtool.models import Strategy as _StrategyRow
from tradingtool.models import StrategyPromotionLog as _LogRow


def _with(session: AsyncSession) -> Callable[[], AsyncIterator[AsyncSession]]:
    async def _override() -> AsyncIterator[AsyncSession]:
        yield session

    return _override


@pytest.mark.integration
async def test_candidates_excludes_live_and_twins(db_session: AsyncSession) -> None:
    session = db_session
    session.add(
        _StrategyRow(
            name="dual_momentum_weekly",
            markets=["US"],
            mode="paper",
            status="enabled",
            capital_allocated=Decimal("10000"),
            capital_currency="EUR",
            config={},
            promotion_criteria={},
        )
    )
    session.add(
        _StrategyRow(
            name="dual_momentum_weekly_paper_twin",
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
    app.dependency_overrides[get_session_dep] = _with(session)
    try:
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            r = await client.get("/promotion/candidates")
    finally:
        app.dependency_overrides.pop(get_session_dep, None)
    assert r.status_code == 200
    names = [c["name"] for c in r.json()]
    assert "dual_momentum_weekly" in names
    assert "dual_momentum_weekly_paper_twin" not in names


@pytest.mark.integration
async def test_log_returns_recent_promotions(db_session: AsyncSession) -> None:
    session = db_session
    session.add(
        _StrategyRow(
            name="dual_momentum_weekly",
            markets=["US"],
            mode="live",
            status="enabled",
            capital_allocated=Decimal("5000"),
            capital_currency="EUR",
            config={},
            promotion_criteria={},
        )
    )
    await session.flush()
    session.add(
        _LogRow(
            strategy_name="dual_momentum_weekly",
            from_mode="paper",
            to_mode="live",
            capital=Decimal("5000"),
            capital_currency="EUR",
            criteria_snapshot={},
            performed_by="ops",
        )
    )
    await session.flush()
    app.dependency_overrides[get_session_dep] = _with(session)
    try:
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            r = await client.get("/promotion/log")
    finally:
        app.dependency_overrides.pop(get_session_dep, None)
    assert r.status_code == 200
    body = r.json()
    assert len(body) == 1
    assert body[0]["to_mode"] == "live"


@pytest.mark.integration
async def test_promote_rejects_when_criteria_not_met(
    db_session: AsyncSession,
) -> None:
    session = db_session
    session.add(
        _StrategyRow(
            name="dual_momentum_weekly",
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
    app.dependency_overrides[get_session_dep] = _with(session)
    try:
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            r = await client.post(
                "/promotion/dual_momentum_weekly",
                json={"capital_eur": "5000", "by": "ops", "force": False},
            )
    finally:
        app.dependency_overrides.pop(get_session_dep, None)
    assert r.status_code == 422
    assert r.json()["detail"]["error"] == "criteria_not_met"


@pytest.mark.integration
async def test_promote_force_succeeds(db_session: AsyncSession) -> None:
    session = db_session
    session.add(
        _StrategyRow(
            name="dual_momentum_weekly",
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
    app.dependency_overrides[get_session_dep] = _with(session)
    try:
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            r = await client.post(
                "/promotion/dual_momentum_weekly",
                json={"capital_eur": "5000", "by": "ops", "force": True},
            )
    finally:
        app.dependency_overrides.pop(get_session_dep, None)
    assert r.status_code == 204
