"""quarantine_service — per-(strategy, ticker) news quarantine.

Four operations:
  - quarantine_ticker(...) UPSERT a row on (strategy_name, ticker).
    On insert, started_at = now(); on update, started_at is preserved
    and only expires_at/reason/news_event_id are refreshed.
  - is_quarantined(...) point-query for the execution-engine gate.
  - list_active(...) for UI surfaces (StrategyDetail + dashboard alerts).
  - get_quarantined_set(...) flat set of tickers — what the execution
    engine actually wants per tick (no per-row metadata needed).

All time comparisons are TZ-aware UTC. Tests pass `now=` for determinism.
"""

from __future__ import annotations

import logging
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from tradingtool.models import TickerQuarantine

logger = logging.getLogger(__name__)


async def quarantine_ticker(
    session: AsyncSession,
    *,
    strategy_name: str,
    ticker: str,
    expires_at: datetime,
    source: str,
    reason: str,
    news_event_id: UUID | None = None,
    started_at: datetime | None = None,
) -> TickerQuarantine:
    """UPSERT a quarantine row on the (strategy_name, ticker) pair.

    On insert: full row. ``started_at`` defaults to the DB's NOW() unless
    an explicit value is supplied (e.g. received_at of the triggering event).
    On update: extend expires_at, replace reason + news_event_id.
    started_at is INSERT-only — not touched on conflict update.

    Caller is responsible for committing the session.
    """
    values: dict[str, object] = {
        "strategy_name": strategy_name,
        "ticker": ticker,
        "expires_at": expires_at,
        "source": source,
        "reason": reason,
        "news_event_id": news_event_id,
    }
    if started_at is not None:
        values["started_at"] = started_at
    insert_stmt = pg_insert(TickerQuarantine).values(**values)
    stmt = insert_stmt.on_conflict_do_update(
        index_elements=["strategy_name", "ticker"],
        set_={
            "expires_at": insert_stmt.excluded.expires_at,
            "reason": insert_stmt.excluded.reason,
            "news_event_id": insert_stmt.excluded.news_event_id,
        },
    )
    await session.execute(stmt)
    await session.flush()

    # SQLAlchemy's async identity cache returns the pre-UPSERT instance
    # when the row already existed in this session. Force a round-trip
    # via session.refresh() to read the committed state from Postgres.
    select_stmt = select(TickerQuarantine).where(
        TickerQuarantine.strategy_name == strategy_name,
        TickerQuarantine.ticker == ticker,
    )
    result = await session.execute(select_stmt)
    row = result.scalar_one()
    await session.refresh(row)

    logger.info(
        "quarantine_ticker strategy=%s ticker=%s expires_at=%s source=%s",
        strategy_name,
        ticker,
        expires_at.isoformat(),
        source,
    )
    return row


async def is_quarantined(
    session: AsyncSession,
    *,
    strategy_name: str,
    ticker: str,
    now: datetime | None = None,
) -> bool:
    """Return True iff an active row exists for (strategy_name, ticker)."""
    cutoff = now or datetime.now(UTC)
    stmt = (
        select(TickerQuarantine.id)
        .where(
            TickerQuarantine.strategy_name == strategy_name,
            TickerQuarantine.ticker == ticker,
            TickerQuarantine.expires_at > cutoff,
        )
        .limit(1)
    )
    result = await session.execute(stmt)
    return result.scalar_one_or_none() is not None


async def list_active(
    session: AsyncSession,
    *,
    strategy_name: str | None = None,
    now: datetime | None = None,
) -> list[TickerQuarantine]:
    """Return active rows, ordered by soonest expiry first.

    Without `strategy_name`, returns active rows across all strategies
    (used by dashboard alert builder).
    """
    cutoff = now or datetime.now(UTC)
    stmt = (
        select(TickerQuarantine)
        .where(TickerQuarantine.expires_at > cutoff)
        .order_by(TickerQuarantine.expires_at.asc())
    )
    if strategy_name is not None:
        stmt = stmt.where(TickerQuarantine.strategy_name == strategy_name)
    return list((await session.execute(stmt)).scalars().all())


async def get_quarantined_set(
    session: AsyncSession,
    *,
    strategy_name: str,
    now: datetime | None = None,
) -> set[str]:
    """Flat set of currently-quarantined tickers for one strategy.

    Used by the execution engine on each tick: one query → set membership
    test per signal. Cheap (≤ universe size).
    """
    cutoff = now or datetime.now(UTC)
    stmt = select(TickerQuarantine.ticker).where(
        TickerQuarantine.strategy_name == strategy_name,
        TickerQuarantine.expires_at > cutoff,
    )
    rows = (await session.execute(stmt)).scalars().all()
    return set(rows)
