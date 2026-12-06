"""Pre-trade gate refuses ticks whose strategy.universe isn't a subset of
the current market_universe.
"""

from __future__ import annotations

from unittest.mock import AsyncMock

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from tradingtool.models import Market
from tradingtool.services import market_universe_service as svc
from tradingtool.services.execution_engine import (
    PreTradeContext,
    RejectionReason,
    check_pre_trade,
)
from tradingtool.settings import get_settings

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


def _ctx(name: str = "dual_momentum_weekly") -> PreTradeContext:
    return PreTradeContext(
        strategy_name=name,
        strategy_mode="paper",
        strategy_status="enabled",
        live_strategy_count=0,
    )


def _market_open_broker() -> AsyncMock:
    broker = AsyncMock()
    broker.is_market_open = AsyncMock(return_value=True)
    return broker


async def test_pre_trade_allows_when_subset_holds(
    db_session: AsyncSession,
) -> None:
    """Seed the full universe → strategy.universe is a subset → gate passes."""
    _seed_us_market(db_session)
    await svc.seed_from_strategies(db_session)
    await db_session.flush()

    result = await check_pre_trade(
        ctx=_ctx(),
        broker=_market_open_broker(),
        settings=get_settings(),
        session=db_session,
    )
    # subset gate passes; broker is_market_open returns True → result is None
    assert result is None


async def test_pre_trade_refuses_when_ticker_missing(
    db_session: AsyncSession,
) -> None:
    """Seed everything EXCEPT SPY → dual_momentum_weekly is no longer a subset."""
    from sqlalchemy import delete

    from tradingtool.models import MarketUniverse

    _seed_us_market(db_session)
    await svc.seed_from_strategies(db_session)
    # Remove SPY directly (bypass the API conflict guard — we WANT a missing ticker).
    await db_session.execute(
        delete(MarketUniverse).where(
            MarketUniverse.market_code == "US",
            MarketUniverse.ticker == "SPY",
        )
    )
    await db_session.flush()

    result = await check_pre_trade(
        ctx=_ctx(),
        broker=_market_open_broker(),
        settings=get_settings(),
        session=db_session,
    )
    assert result == RejectionReason.GATE_UNIVERSE_NOT_SUBSET


async def test_pre_trade_subset_skipped_when_session_is_none() -> None:
    """No session → unit-test path → no DB lookup → no subset gate."""
    # Without a session, the gate cannot consult market_universe; it should
    # simply not run (no exception, no rejection from the subset check).
    result = await check_pre_trade(
        ctx=_ctx(),
        broker=_market_open_broker(),
        settings=get_settings(),
        session=None,
    )
    # The market-open check still runs; with the mock returning True, this returns None.
    assert result is None
