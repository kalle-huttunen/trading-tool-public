"""news_ingest_job — every-60s orchestrator for the defensive news layer.

Compose: ingest_since → apply_actions → publish SSE for each quarantine.

Symbols = union of every strategy's universe (resolved from the strategy
CLASS via resolve_strategy_class, not from the DB row's config field).

`since` = most recent received_at across the same provider, fall back
to (now - 5 min) if no rows exist yet (cold start).
"""

from __future__ import annotations

import logging
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from tradingtool.clients.news import AlpacaNewsClient, NewsClient
from tradingtool.db import get_session
from tradingtool.models import NewsEvent as NewsEventRow
from tradingtool.models import Strategy
from tradingtool.services.news_action_service import apply_actions
from tradingtool.services.news_ingest_service import ingest_since
from tradingtool.services.realtime_bus import publish
from tradingtool.settings import get_settings
from tradingtool.strategies import resolve_strategy_class

logger = logging.getLogger(__name__)

_COLD_START_LOOKBACK = timedelta(minutes=5)
_PROVIDER = "alpaca"


async def news_ingest_job(
    *,
    session: AsyncSession | None = None,
    client: NewsClient | None = None,
) -> int:
    """Returns the number of distinct strategies quarantined this tick."""
    if session is not None:
        return await _run(session=session, client=client)
    async with get_session() as new_session:
        n = await _run(session=new_session, client=client)
        await new_session.commit()
        return n


async def _run(*, session: AsyncSession, client: NewsClient | None) -> int:
    settings = get_settings()
    symbols = await _collect_symbols(session)
    if not symbols:
        logger.info("news_ingest_skip reason=no_strategy_universe")
        return 0

    since = await _next_since(session)

    owned: AlpacaNewsClient | None = None
    if client is None:
        owned = AlpacaNewsClient.from_settings(settings)
        client = owned
    try:
        new_rows = await ingest_since(session, client=client, symbols=symbols, since=since)
    finally:
        if owned is not None:
            await owned.close()

    if not new_rows:
        return 0

    results = await apply_actions(session, new_events=new_rows)
    quarantined = {
        r.strategy_name for r in results if r.action == "quarantine" and r.strategy_name is not None
    }
    for strategy_name in sorted(quarantined):
        await publish(session, "ticker_quarantine_changed", key=strategy_name)
    if quarantined:
        logger.info("news_ingest_quarantine_published strategies=%s", sorted(quarantined))
    logger.info(
        "news_ingest_tick fetched=%d quarantined_strategies=%d",
        len(new_rows),
        len(quarantined),
    )
    return len(quarantined)


async def _collect_symbols(session: AsyncSession) -> list[str]:
    """Union of every registered strategy's universe (read from class)."""
    stmt = select(Strategy)
    rows = (await session.execute(stmt)).scalars().all()
    universe: set[str] = set()
    for s in rows:
        try:
            cls = resolve_strategy_class(s.name)
        except KeyError:
            continue  # DB row exists but class deleted; skip
        universe.update(cls.universe)
    return sorted(universe)


async def _next_since(session: AsyncSession) -> datetime:
    stmt = select(func.max(NewsEventRow.received_at)).where(NewsEventRow.provider == _PROVIDER)
    latest = (await session.execute(stmt)).scalar_one_or_none()
    if latest is not None:
        return latest
    return datetime.now(UTC) - _COLD_START_LOOKBACK
