"""quarantine_sweep_job — retains rows whose expires_at is within 30 days.

Anything older is deleted (audit retention matches news_events).
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select

from tradingtool.models import Strategy, TickerQuarantine
from tradingtool.services.quarantine_service import quarantine_ticker
from tradingtool.services.scheduler.jobs.quarantine_sweep import (
    quarantine_sweep_job,
)

pytestmark = pytest.mark.integration


async def _make_strategy(session, name: str) -> Strategy:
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


async def test_sweep_deletes_rows_older_than_30_days(db_session):
    await _make_strategy(db_session, "s_one")
    now = datetime.now(UTC)
    old = now - timedelta(days=31)
    fresh_expired = now - timedelta(days=2)
    active = now + timedelta(hours=1)

    await quarantine_ticker(
        db_session,
        strategy_name="s_one",
        ticker="OLD",
        expires_at=old,
        source="news",
        reason="stale",
    )
    await quarantine_ticker(
        db_session,
        strategy_name="s_one",
        ticker="RECENT_EXPIRED",
        expires_at=fresh_expired,
        source="news",
        reason="recent-expired",
    )
    await quarantine_ticker(
        db_session,
        strategy_name="s_one",
        ticker="ACTIVE",
        expires_at=active,
        source="news",
        reason="active",
    )
    await db_session.flush()  # NOT commit() — see prompt header

    deleted = await quarantine_sweep_job(session=db_session)

    assert deleted == 1
    remaining = {
        r.ticker for r in (await db_session.execute(select(TickerQuarantine))).scalars().all()
    }
    assert remaining == {"RECENT_EXPIRED", "ACTIVE"}
