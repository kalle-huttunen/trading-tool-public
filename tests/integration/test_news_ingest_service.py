"""Integration: news_ingest_service.ingest_since.

Verifies persist + dedup against postgres. The Alpaca client is a
hand-rolled stub (not a MagicMock) so the contract is duck-typed.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

import pytest
from sqlalchemy import delete, select

from tradingtool.models import NewsEvent as NewsEventRow
from tradingtool.schemas.news import NewsEvent
from tradingtool.services.news_ingest_service import ingest_since


class _StubNewsClient:
    """Returns a canned response. Caller-controlled."""

    def __init__(self, events: list[NewsEvent]) -> None:
        self._events = events
        self.calls: list[dict[str, Any]] = []

    async def fetch_since(
        self,
        *,
        symbols: list[str],
        since: datetime,
        limit: int = 50,
    ) -> list[NewsEvent]:
        self.calls.append({"symbols": symbols, "since": since, "limit": limit})
        return list(self._events)


def _evt(eid: str, ticker: str, headline: str = "h") -> NewsEvent:
    return NewsEvent(
        provider_event_id=eid,
        headline=headline,
        summary="",
        url=f"https://example.com/{eid}",
        tickers=[ticker],
        published_at=datetime(2026, 5, 17, 14, 0, tzinfo=UTC),
    )


@pytest.mark.integration
@pytest.mark.asyncio
async def test_ingest_persists_new_events(db_session: Any) -> None:
    await db_session.execute(delete(NewsEventRow))
    await db_session.commit()

    stub = _StubNewsClient([_evt("alpaca-1", "SPY"), _evt("alpaca-2", "QQQ")])
    rows = await ingest_since(
        db_session,
        client=stub,
        symbols=["SPY", "QQQ"],
        since=datetime(2026, 5, 17, 12, 0, tzinfo=UTC),
    )
    await db_session.commit()

    assert len(rows) == 2
    persisted = (
        (await db_session.execute(select(NewsEventRow).order_by(NewsEventRow.provider_event_id)))
        .scalars()
        .all()
    )
    assert [r.provider_event_id for r in persisted] == ["alpaca-1", "alpaca-2"]
    assert persisted[0].provider == "alpaca"
    assert persisted[0].tickers == ["SPY"]
    assert persisted[0].action_taken is None  # not classified by ingest


@pytest.mark.integration
@pytest.mark.asyncio
async def test_ingest_skips_duplicates(db_session: Any) -> None:
    await db_session.execute(delete(NewsEventRow))
    await db_session.commit()

    # First call inserts both.
    stub_a = _StubNewsClient([_evt("alpaca-1", "SPY"), _evt("alpaca-2", "QQQ")])
    rows_a = await ingest_since(
        db_session,
        client=stub_a,
        symbols=["SPY", "QQQ"],
        since=datetime(2026, 5, 17, 12, 0, tzinfo=UTC),
    )
    await db_session.commit()
    assert len(rows_a) == 2

    # Second call returns the same two from the stub PLUS one new.
    stub_b = _StubNewsClient(
        [_evt("alpaca-1", "SPY"), _evt("alpaca-2", "QQQ"), _evt("alpaca-3", "IWM")]
    )
    rows_b = await ingest_since(
        db_session,
        client=stub_b,
        symbols=["SPY", "QQQ", "IWM"],
        since=datetime(2026, 5, 17, 12, 0, tzinfo=UTC),
    )
    await db_session.commit()
    assert len(rows_b) == 1  # only the new one
    assert rows_b[0].provider_event_id == "alpaca-3"

    # Total rows in table = 3
    total = (await db_session.execute(select(NewsEventRow))).scalars().all()
    assert len(total) == 3


@pytest.mark.integration
@pytest.mark.asyncio
async def test_ingest_empty_symbols_skips_call(db_session: Any) -> None:
    await db_session.execute(delete(NewsEventRow))
    await db_session.commit()

    stub = _StubNewsClient([])
    rows = await ingest_since(
        db_session,
        client=stub,
        symbols=[],
        since=datetime(2026, 5, 17, 12, 0, tzinfo=UTC),
    )
    assert rows == []
    assert stub.calls == []  # short-circuit: never called client
