import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from scripts.seed_markets import seed_markets
from tradingtool.models import Market


@pytest.mark.integration
@pytest.mark.asyncio
async def test_seed_markets_creates_us_row(db_session: AsyncSession) -> None:
    await seed_markets(db_session)

    result = await db_session.execute(select(Market).where(Market.code == "US"))
    us = result.scalar_one()
    assert us.timezone == "America/New_York"
    assert us.currency == "USD"
    assert us.calendar == "NYSE"
    assert us.broker_binding == "alpaca"


@pytest.mark.integration
@pytest.mark.asyncio
async def test_seed_markets_is_idempotent(db_session: AsyncSession) -> None:
    await seed_markets(db_session)
    await seed_markets(db_session)  # second run must not raise

    result = await db_session.execute(select(Market).where(Market.code == "US"))
    rows = result.scalars().all()
    assert len(rows) == 1
