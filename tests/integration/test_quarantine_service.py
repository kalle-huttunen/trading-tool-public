"""quarantine_service integration tests — exercise UPSERT, is_quarantined, list_active.

Marked @pytest.mark.integration because we touch the DB. (The
service has no pure-Python codepath worth a separate unit tier.)
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select

from tradingtool.models import Strategy, TickerQuarantine
from tradingtool.services import quarantine_service as qs

pytestmark = pytest.mark.integration


async def _onboard(session, name: str = "test_strat") -> Strategy:
    s = Strategy(
        name=name,
        markets=["US"],
        mode="paper",
        status="enabled",
        capital_allocated=10000,
        capital_currency="USD",
    )
    session.add(s)
    await session.flush()
    return s


async def test_quarantine_ticker_inserts_first_call(db_session):
    await _onboard(db_session)
    expires = datetime(2026, 5, 20, tzinfo=UTC)
    row = await qs.quarantine_ticker(
        db_session,
        strategy_name="test_strat",
        ticker="TLT",
        expires_at=expires,
        source="news",
        reason="event 42: TLT outflows",
        news_event_id=None,
    )
    assert row.strategy_name == "test_strat"
    assert row.ticker == "TLT"
    assert row.expires_at == expires
    assert row.source == "news"


async def test_quarantine_ticker_extends_on_second_call(db_session):
    await _onboard(db_session)
    early = datetime(2026, 5, 19, tzinfo=UTC)
    later = datetime(2026, 5, 21, tzinfo=UTC)
    first = await qs.quarantine_ticker(
        db_session,
        strategy_name="test_strat",
        ticker="TLT",
        expires_at=early,
        source="news",
        reason="event A",
    )
    started_first = first.started_at

    second = await qs.quarantine_ticker(
        db_session,
        strategy_name="test_strat",
        ticker="TLT",
        expires_at=later,
        source="news",
        reason="event B",
    )

    assert second.expires_at == later
    assert second.reason == "event B"
    # started_at is preserved on UPSERT.
    assert second.started_at == started_first
    # Still exactly one row in the table for this pair.
    rows = (
        (
            await db_session.execute(
                select(TickerQuarantine).where(
                    TickerQuarantine.strategy_name == "test_strat",
                    TickerQuarantine.ticker == "TLT",
                )
            )
        )
        .scalars()
        .all()
    )
    assert len(rows) == 1


async def test_is_quarantined_active_row(db_session):
    await _onboard(db_session)
    future = datetime.now(UTC) + timedelta(hours=1)
    await qs.quarantine_ticker(
        db_session,
        strategy_name="test_strat",
        ticker="TLT",
        expires_at=future,
        source="news",
        reason="x",
    )
    assert await qs.is_quarantined(db_session, strategy_name="test_strat", ticker="TLT")


async def test_is_quarantined_expired_row(db_session):
    await _onboard(db_session)
    past = datetime.now(UTC) - timedelta(hours=1)
    await qs.quarantine_ticker(
        db_session,
        strategy_name="test_strat",
        ticker="TLT",
        expires_at=past,
        source="news",
        reason="x",
    )
    assert not await qs.is_quarantined(db_session, strategy_name="test_strat", ticker="TLT")


async def test_is_quarantined_missing_row(db_session):
    await _onboard(db_session)
    assert not await qs.is_quarantined(db_session, strategy_name="test_strat", ticker="QQQ")


async def test_is_quarantined_explicit_now(db_session):
    """is_quarantined accepts an explicit `now` for test-time control."""
    await _onboard(db_session)
    fixed_expiry = datetime(2026, 6, 1, 12, 0, tzinfo=UTC)
    await qs.quarantine_ticker(
        db_session,
        strategy_name="test_strat",
        ticker="TLT",
        expires_at=fixed_expiry,
        source="news",
        reason="x",
    )
    just_before = datetime(2026, 6, 1, 11, 59, tzinfo=UTC)
    just_after = datetime(2026, 6, 1, 12, 1, tzinfo=UTC)
    assert await qs.is_quarantined(
        db_session, strategy_name="test_strat", ticker="TLT", now=just_before
    )
    assert not await qs.is_quarantined(
        db_session, strategy_name="test_strat", ticker="TLT", now=just_after
    )


async def test_list_active_filters_expired(db_session):
    await _onboard(db_session)
    future = datetime.now(UTC) + timedelta(hours=1)
    past = datetime.now(UTC) - timedelta(hours=1)
    await qs.quarantine_ticker(
        db_session,
        strategy_name="test_strat",
        ticker="TLT",
        expires_at=future,
        source="news",
        reason="active",
    )
    await qs.quarantine_ticker(
        db_session,
        strategy_name="test_strat",
        ticker="QQQ",
        expires_at=past,
        source="news",
        reason="expired",
    )
    rows = await qs.list_active(db_session, strategy_name="test_strat")
    tickers = {r.ticker for r in rows}
    assert tickers == {"TLT"}


async def test_list_active_orders_by_soonest_expiry(db_session):
    await _onboard(db_session)
    now = datetime.now(UTC)
    soon = now + timedelta(hours=1)
    later = now + timedelta(hours=2)
    await qs.quarantine_ticker(
        db_session,
        strategy_name="test_strat",
        ticker="LATER",
        expires_at=later,
        source="news",
        reason="x",
    )
    await qs.quarantine_ticker(
        db_session,
        strategy_name="test_strat",
        ticker="SOON",
        expires_at=soon,
        source="news",
        reason="y",
    )
    rows = await qs.list_active(db_session, strategy_name="test_strat")
    assert [r.ticker for r in rows] == ["SOON", "LATER"]


async def test_list_active_cross_strategy_returns_all(db_session):
    """list_active() with no strategy_name returns rows across strategies."""
    await _onboard(db_session, name="s_alpha")
    await _onboard(db_session, name="s_beta")
    now = datetime.now(UTC)
    later = now + timedelta(hours=2)
    soon = now + timedelta(hours=1)
    await qs.quarantine_ticker(
        db_session,
        strategy_name="s_alpha",
        ticker="ALPHA",
        expires_at=later,
        source="news",
        reason="alpha",
    )
    await qs.quarantine_ticker(
        db_session,
        strategy_name="s_beta",
        ticker="BETA",
        expires_at=soon,
        source="news",
        reason="beta",
    )
    rows = await qs.list_active(db_session)
    assert [(r.strategy_name, r.ticker) for r in rows] == [
        ("s_beta", "BETA"),
        ("s_alpha", "ALPHA"),
    ]


async def test_get_quarantined_set_returns_tickers_only(db_session):
    await _onboard(db_session)
    future = datetime.now(UTC) + timedelta(hours=1)
    await qs.quarantine_ticker(
        db_session,
        strategy_name="test_strat",
        ticker="TLT",
        expires_at=future,
        source="news",
        reason="x",
    )
    await qs.quarantine_ticker(
        db_session,
        strategy_name="test_strat",
        ticker="QQQ",
        expires_at=future,
        source="news",
        reason="y",
    )
    result = await qs.get_quarantined_set(db_session, strategy_name="test_strat")
    assert result == {"TLT", "QQQ"}
