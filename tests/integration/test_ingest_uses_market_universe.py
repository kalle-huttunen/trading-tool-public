"""Verify the ingest job's universe source is now market_universe, not the
strategy-class union.

The migration is schema-only; tests seed markets.US and the universe rows
themselves.
"""

from __future__ import annotations

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from tradingtool.models import Market
from tradingtool.services import market_universe_service as svc
from tradingtool.services.scheduler.jobs.ingest import universe_for_market

pytestmark = pytest.mark.integration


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


async def test_ingest_universe_reads_from_market_universe(
    db_session: AsyncSession,
) -> None:
    _seed_us_market(db_session)
    # Insert exactly two tickers — NOT what the strategy declares.
    for ticker in ("FOO", "BAR"):
        await svc.add_ticker(
            db_session,
            market_code="US",
            ticker=ticker,
            changed_by="test",
            reason="test",
            broker=None,
            skip_broker_probe=True,
        )
    await db_session.flush()

    tickers = await universe_for_market(session=db_session, market_code="US")
    assert tickers == ["BAR", "FOO"]  # alphabetical


async def test_ingest_universe_returns_empty_when_no_rows(
    db_session: AsyncSession,
) -> None:
    _seed_us_market(db_session)
    await db_session.flush()

    tickers = await universe_for_market(session=db_session, market_code="US")
    assert tickers == []
