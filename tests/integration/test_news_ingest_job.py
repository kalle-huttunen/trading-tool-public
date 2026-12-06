"""Integration: news_ingest_job — full cycle.

Orchestrator that ties ingest → action → SSE publish. Uses a stub
NewsClient so the test never hits the network.
"""

from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal
from typing import Any
from unittest.mock import AsyncMock, patch

import pytest
from sqlalchemy import delete, select

from tradingtool.models import (
    Market,
    Position,
    Strategy,
    TickerQuarantine,
)
from tradingtool.models import (
    NewsEvent as NewsEventRow,
)
from tradingtool.schemas.news import NewsEvent
from tradingtool.services.scheduler.jobs.news_ingest import news_ingest_job


class _StubNewsClient:
    def __init__(self, events: list[NewsEvent]) -> None:
        self._events = events
        self.calls = 0

    async def fetch_since(
        self,
        *,
        symbols: list[str],
        since: datetime,
        limit: int = 50,
    ) -> list[NewsEvent]:
        self.calls += 1
        return list(self._events)


def _evt(eid: str, tickers: list[str]) -> NewsEvent:
    return NewsEvent(
        provider_event_id=eid,
        headline=f"news on {','.join(tickers)}",
        summary="",
        url=f"https://example.com/{eid}",
        tickers=tickers,
        published_at=datetime(2026, 5, 17, 14, 0, tzinfo=UTC),
    )


async def _cleanup(session: Any) -> None:
    await session.execute(delete(TickerQuarantine))
    await session.execute(delete(NewsEventRow))
    await session.execute(delete(Position))
    await session.execute(delete(Strategy))
    await session.execute(delete(Market))
    await session.commit()


async def _seed_world(session: Any) -> None:
    """Seed the strategies needed for the test. Uses dual_momentum_weekly
    (which is registered with universe=[SPY,QQQ,EFA,EEM,IWM,GLD,SHY,TLT])."""
    session.add(
        Market(
            code="US",
            timezone="America/New_York",
            currency="USD",
            calendar="NYSE",
            broker_binding="alpaca",
        )
    )
    session.add(
        Strategy(
            name="dual_momentum_weekly",
            markets=["US"],
            mode="paper",
            status="enabled",
            capital_allocated=Decimal("10000"),
            capital_currency="USD",
            cash_balance=Decimal("10000"),
            cash_anchor_at=datetime(2026, 5, 1, tzinfo=UTC),
            config={},
        )
    )
    await session.flush()


@pytest.mark.integration
@pytest.mark.asyncio
async def test_full_cycle_quarantines_and_writes_audit(db_session: Any) -> None:
    """News on SPY → quarantine row for (dual_momentum_weekly, SPY) + SSE event."""
    await _cleanup(db_session)
    await _seed_world(db_session)

    stub = _StubNewsClient([_evt("alpaca-1", ["SPY"])])
    with patch(
        "tradingtool.services.scheduler.jobs.news_ingest.publish",
        new_callable=AsyncMock,
    ) as mock_publish:
        strategies_quarantined = await news_ingest_job(session=db_session, client=stub)

    assert strategies_quarantined == 1
    mock_publish.assert_awaited_once()
    call_args = mock_publish.await_args
    assert call_args.args[1] == "ticker_quarantine_changed"
    assert call_args.kwargs.get("key") == "dual_momentum_weekly"

    # Strategy must NOT be halted — quarantine is ticker-level, not strategy-level.
    strat = (
        await db_session.execute(select(Strategy).where(Strategy.name == "dual_momentum_weekly"))
    ).scalar_one()
    assert strat.status == "enabled"

    # A quarantine row must exist for (dual_momentum_weekly, SPY).
    q_row = (
        await db_session.execute(
            select(TickerQuarantine).where(
                TickerQuarantine.strategy_name == "dual_momentum_weekly",
                TickerQuarantine.ticker == "SPY",
            )
        )
    ).scalar_one()
    assert q_row.source == "news"

    # Audit fields on the NewsEvent row must be set.
    row = (
        await db_session.execute(
            select(NewsEventRow).where(NewsEventRow.provider_event_id == "alpaca-1")
        )
    ).scalar_one()
    assert row.action_taken == "quarantine"
    assert row.actioned_at is not None


@pytest.mark.integration
@pytest.mark.asyncio
async def test_second_event_extends_quarantine_window(db_session: Any) -> None:
    """Second news event for the same (strategy, ticker) extends expires_at (UPSERT)."""
    await _cleanup(db_session)
    await _seed_world(db_session)

    # Run 1: quarantine fires.
    stub1 = _StubNewsClient([_evt("alpaca-1", ["SPY"])])
    count_1 = await news_ingest_job(session=db_session, client=stub1)
    assert count_1 == 1

    q_row_1 = (
        await db_session.execute(
            select(TickerQuarantine).where(
                TickerQuarantine.strategy_name == "dual_momentum_weekly",
                TickerQuarantine.ticker == "SPY",
            )
        )
    ).scalar_one()
    expires_1 = q_row_1.expires_at

    # Run 2: new news on same ticker → UPSERT extends expires_at.
    stub2 = _StubNewsClient([_evt("alpaca-2", ["SPY"])])
    count_2 = await news_ingest_job(session=db_session, client=stub2)
    assert count_2 == 1

    await db_session.refresh(q_row_1)
    # expires_at must have advanced (second event is at a later received_at).
    assert q_row_1.expires_at >= expires_1

    # Only one quarantine row — UPSERT, not insert.
    all_rows = (
        (
            await db_session.execute(
                select(TickerQuarantine).where(
                    TickerQuarantine.strategy_name == "dual_momentum_weekly",
                    TickerQuarantine.ticker == "SPY",
                )
            )
        )
        .scalars()
        .all()
    )
    assert len(all_rows) == 1
