"""news_ingest_service — persist new news events, idempotent on (provider, event_id).

Only writer to news_events. Dedup is by the unique constraint
uq_news_provider_event_id. Returns the rows that were actually
inserted (not the duplicates Alpaca re-emits when an article updates).

The caller (news_ingest_job) owns the transaction.
"""

from __future__ import annotations

import logging
from datetime import datetime

from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from tradingtool.clients.news import NewsClient
from tradingtool.models import NewsEvent as NewsEventRow

logger = logging.getLogger(__name__)

_PROVIDER = "alpaca"


async def ingest_since(
    session: AsyncSession,
    *,
    client: NewsClient,
    symbols: list[str],
    since: datetime,
    limit: int = 50,
) -> list[NewsEventRow]:
    """Fetch via the client, persist new rows, return them.

    No-op (returns []) when `symbols` is empty.

    Idempotency: ON CONFLICT (provider, provider_event_id) DO NOTHING.
    Re-running with overlapping windows is safe and produces no extra rows.
    """
    if not symbols:
        return []

    events = await client.fetch_since(symbols=symbols, since=since, limit=limit)
    if not events:
        return []

    rows_to_insert = [
        {
            "provider": _PROVIDER,
            "provider_event_id": e.provider_event_id,
            "published_at": e.published_at,
            "headline": e.headline,
            "summary": e.summary,
            "url": e.url,
            "tickers": e.tickers,
        }
        for e in events
    ]
    stmt = (
        pg_insert(NewsEventRow)
        .values(rows_to_insert)
        .on_conflict_do_nothing(index_elements=["provider", "provider_event_id"])
        .returning(NewsEventRow)
    )
    result = await session.execute(stmt)
    inserted = list(result.scalars().all())
    logger.info(
        "news_ingest_ok fetched=%d persisted=%d skipped_duplicates=%d",
        len(events),
        len(inserted),
        len(events) - len(inserted),
    )
    return inserted
