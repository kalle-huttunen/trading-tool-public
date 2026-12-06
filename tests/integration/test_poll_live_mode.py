"""Dynamic ACTIVE_MODES — poll only modes that have strategies in them."""

from __future__ import annotations

from decimal import Decimal

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from tradingtool.models import Market, Strategy
from tradingtool.services.scheduler.jobs.poll import resolve_active_modes


async def _seed_market(db_session: AsyncSession) -> None:
    db_session.add(
        Market(
            code="US",
            timezone="America/New_York",
            currency="USD",
            calendar="NYSE",
            broker_binding="alpaca",
        )
    )
    await db_session.flush()


@pytest.mark.integration
async def test_no_strategies_returns_empty(db_session: AsyncSession) -> None:
    await _seed_market(db_session)
    assert await resolve_active_modes(session=db_session) == ()


@pytest.mark.integration
async def test_only_paper_strategies_returns_paper(db_session: AsyncSession) -> None:
    await _seed_market(db_session)
    db_session.add(
        Strategy(
            name="s1",
            markets=["US"],
            mode="paper",
            status="enabled",
            capital_allocated=Decimal("0"),
            capital_currency="EUR",
            config={},
            promotion_criteria={},
        )
    )
    await db_session.flush()
    assert await resolve_active_modes(session=db_session) == ("paper",)


@pytest.mark.integration
async def test_live_and_paper_returns_both(db_session: AsyncSession) -> None:
    await _seed_market(db_session)
    db_session.add(
        Strategy(
            name="s_paper",
            markets=["US"],
            mode="paper",
            status="enabled",
            capital_allocated=Decimal("0"),
            capital_currency="EUR",
            config={},
            promotion_criteria={},
        )
    )
    db_session.add(
        Strategy(
            name="s_live",
            markets=["US"],
            mode="live",
            status="enabled",
            capital_allocated=Decimal("10000"),
            capital_currency="EUR",
            config={},
            promotion_criteria={},
        )
    )
    await db_session.flush()
    modes = await resolve_active_modes(session=db_session)
    assert set(modes) == {"paper", "live"}
