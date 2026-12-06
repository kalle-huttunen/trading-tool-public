"""seed_from_strategies should populate market_universe from list_strategies()
and be idempotent on re-run.

Tests need to seed markets.US themselves because migration 0004 is schema-only
and the test conftest deliberately keeps markets empty so the rollback fixture
covers all per-test state.
"""

from __future__ import annotations

import logging

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from tradingtool.models import Market, MarketUniverse
from tradingtool.services import market_universe_service as svc
from tradingtool.strategies import list_strategies

pytestmark = pytest.mark.integration


def _add_us_market(db_session: AsyncSession) -> None:
    db_session.add(
        Market(
            code="US",
            timezone="America/New_York",
            currency="USD",
            calendar="NYSE",
            broker_binding="alpaca",
        )
    )


@pytest.mark.asyncio
async def test_seed_from_strategies_inserts_every_declared_pair(
    db_session: AsyncSession,
) -> None:
    _add_us_market(db_session)
    await db_session.flush()

    changes = await svc.seed_from_strategies(db_session)
    await db_session.flush()

    expected_pairs = {
        (market, ticker)
        for cls in list_strategies()
        for market in cls.markets
        for ticker in cls.universe
    }
    actual = {
        (r.market_code, r.ticker)
        for r in (await db_session.execute(select(MarketUniverse))).scalars().all()
    }
    assert actual == expected_pairs
    assert len(changes) == len(expected_pairs)


@pytest.mark.asyncio
async def test_seed_from_strategies_is_idempotent(
    db_session: AsyncSession,
) -> None:
    _add_us_market(db_session)
    await db_session.flush()

    first = await svc.seed_from_strategies(db_session)
    await db_session.flush()
    second = await svc.seed_from_strategies(db_session)
    await db_session.flush()

    assert len(first) > 0
    assert second == []


@pytest.mark.asyncio
async def test_seed_from_strategies_skips_missing_market(
    db_session: AsyncSession,
) -> None:
    """If a strategy declares a market that isn't in `markets`, the seed
    logs a warning and skips that market rather than raising.

    Note: caplog doesn't work with session-scoped event loops (pytest-asyncio
    1.3.0 limitation — the caplog handler is installed in the sync context,
    not the session-loop context). A local handler is attached directly to
    the service logger instead.
    """
    # Don't seed markets.US — leave the table empty.
    captured: list[logging.LogRecord] = []

    class _Capture(logging.Handler):
        def emit(self, record: logging.LogRecord) -> None:
            captured.append(record)

    handler = _Capture(level=logging.WARNING)
    svc.logger.addHandler(handler)
    try:
        changes = await svc.seed_from_strategies(db_session)
        await db_session.flush()
    finally:
        svc.logger.removeHandler(handler)

    # Every (market, ticker) was skipped because the market row is missing.
    expected_skip_strategies = sorted(
        {cls.name for cls in list_strategies() for market in cls.markets}
    )
    for strategy_name in expected_skip_strategies:
        assert any(
            "market_universe_seed_skip_market" in r.getMessage()
            and f"strategy={strategy_name}" in r.getMessage()
            for r in captured
        ), f"no skip log for strategy {strategy_name}"
    assert changes == []
