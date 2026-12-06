"""news_action_service v2 (quarantine) integration tests.

Replaces the v1 first-strategy-alphabetical / 24h-cooldown semantics with
per-(strategy, ticker) UPSERT. One row per overlap; second event extends
expires_at on the same row.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from sqlalchemy import select

from tradingtool.models import NewsEvent as NewsEventRow
from tradingtool.models import Strategy, TickerQuarantine
from tradingtool.services import quarantine_service as qs
from tradingtool.services.news_action_service import apply_actions

pytestmark = pytest.mark.integration


async def _make_strategy(session, name: str, status: str = "enabled") -> Strategy:
    s = Strategy(
        name=name,
        markets=["US"],
        mode="paper",
        status=status,
        capital_allocated=10000,
        capital_currency="USD",
    )
    session.add(s)
    await session.flush()
    return s


async def _make_event(
    session,
    *,
    tickers: list[str],
    provider_event_id: str | None = None,
    received_at: datetime | None = None,
) -> NewsEventRow:
    row = NewsEventRow(
        id=uuid4(),
        provider="alpaca",
        provider_event_id=provider_event_id or f"e-{uuid4().hex[:8]}",
        received_at=received_at or datetime.now(UTC),
        published_at=received_at or datetime.now(UTC),
        headline="Test event",
        tickers=tickers,
    )
    session.add(row)
    await session.flush()
    return row


async def test_single_ticker_event_one_strategy_quarantines_one_row(db_session, monkeypatch):
    """Strategy with TLT in universe → one quarantine row for (S, TLT)."""
    monkeypatch.setattr(
        "tradingtool.services.news_action_service._universe_for",
        lambda name: ["TLT", "SPY"] if name == "s_one" else [],
    )
    await _make_strategy(db_session, "s_one")
    event = await _make_event(db_session, tickers=["TLT"])

    results = await apply_actions(db_session, new_events=[event])

    assert len(results) == 1
    assert results[0].action == "quarantine"
    assert results[0].strategy_name == "s_one"
    assert results[0].matched_ticker == "TLT"

    rows = (
        (
            await db_session.execute(
                select(TickerQuarantine).where(
                    TickerQuarantine.strategy_name == "s_one",
                    TickerQuarantine.ticker == "TLT",
                )
            )
        )
        .scalars()
        .all()
    )
    assert len(rows) == 1
    assert rows[0].source == "news"
    assert rows[0].news_event_id == event.id
    expected_expiry = event.received_at + timedelta(hours=24)
    assert rows[0].expires_at == expected_expiry


async def test_multi_strategy_overlap_quarantines_each(db_session, monkeypatch):
    """Two strategies both holding TLT → two quarantine rows."""

    def universe(name: str) -> list[str]:
        return {"s_a": ["TLT"], "s_b": ["TLT", "SPY"]}.get(name, [])

    monkeypatch.setattr("tradingtool.services.news_action_service._universe_for", universe)
    await _make_strategy(db_session, "s_a")
    await _make_strategy(db_session, "s_b")
    event = await _make_event(db_session, tickers=["TLT"])

    results = await apply_actions(db_session, new_events=[event])

    quarantine_results = [r for r in results if r.action == "quarantine"]
    pairs = {(r.strategy_name, r.matched_ticker) for r in quarantine_results}
    assert pairs == {("s_a", "TLT"), ("s_b", "TLT")}


async def test_multi_ticker_event_quarantines_each_ticker(db_session, monkeypatch):
    """Event with [TLT, IEF], strategy with both → two rows for the strategy."""
    monkeypatch.setattr(
        "tradingtool.services.news_action_service._universe_for",
        lambda name: ["TLT", "IEF"] if name == "s_one" else [],
    )
    await _make_strategy(db_session, "s_one")
    event = await _make_event(db_session, tickers=["TLT", "IEF"])

    await apply_actions(db_session, new_events=[event])

    rows = (
        (
            await db_session.execute(
                select(TickerQuarantine).where(TickerQuarantine.strategy_name == "s_one")
            )
        )
        .scalars()
        .all()
    )
    assert {r.ticker for r in rows} == {"TLT", "IEF"}


async def test_repeat_event_extends_expires_at(db_session, monkeypatch):
    """Second event on same (S, T) UPSERTs — expires_at slides forward."""
    monkeypatch.setattr(
        "tradingtool.services.news_action_service._universe_for",
        lambda name: ["TLT"] if name == "s_one" else [],
    )
    await _make_strategy(db_session, "s_one")
    early = datetime(2026, 5, 18, 12, 0, tzinfo=UTC)
    later = datetime(2026, 5, 19, 6, 0, tzinfo=UTC)

    event_a = await _make_event(
        db_session,
        tickers=["TLT"],
        received_at=early,
        provider_event_id="evt-A",
    )
    event_b = await _make_event(
        db_session,
        tickers=["TLT"],
        received_at=later,
        provider_event_id="evt-B",
    )

    await apply_actions(db_session, new_events=[event_a])
    await apply_actions(db_session, new_events=[event_b])

    rows = (
        (
            await db_session.execute(
                select(TickerQuarantine).where(
                    TickerQuarantine.strategy_name == "s_one",
                    TickerQuarantine.ticker == "TLT",
                )
            )
        )
        .scalars()
        .all()
    )
    assert len(rows) == 1
    assert rows[0].expires_at == later + timedelta(hours=24)
    # started_at preserves the first event's time.
    assert rows[0].started_at == early
    # news_event_id moves to the latest.
    assert rows[0].news_event_id == event_b.id


async def test_empty_ticker_event_skips_no_overlap(db_session, monkeypatch):
    monkeypatch.setattr(
        "tradingtool.services.news_action_service._universe_for",
        lambda name: ["TLT"] if name == "s_one" else [],
    )
    await _make_strategy(db_session, "s_one")
    event = await _make_event(db_session, tickers=[])

    results = await apply_actions(db_session, new_events=[event])

    assert len(results) == 1
    assert results[0].action == "skip_no_overlap"
    assert results[0].reason == "empty_tickers"
    assert event.action_taken == "skip_no_overlap"


async def test_no_overlap_event_does_not_quarantine(db_session, monkeypatch):
    monkeypatch.setattr(
        "tradingtool.services.news_action_service._universe_for",
        lambda name: ["SPY"] if name == "s_one" else [],
    )
    await _make_strategy(db_session, "s_one")
    event = await _make_event(db_session, tickers=["TLT"])

    results = await apply_actions(db_session, new_events=[event])

    assert results[0].action == "skip_no_overlap"
    rows = await qs.list_active(db_session, strategy_name="s_one")
    assert rows == []
