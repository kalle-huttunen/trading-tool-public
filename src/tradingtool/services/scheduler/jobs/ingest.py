"""ingest_market_data_job — pulls daily OHLCV per market.

Fired by the scheduler 30 minutes after each market's close. Universe is
read from `market_universe` for that market (the per-market authoritative
list maintained via the /universe UI). Strategies that declare tickers
not in `market_universe` are caught by the pre-trade subset check in
the execution engine.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from datetime import UTC, date, datetime
from typing import Literal

from sqlalchemy.ext.asyncio import AsyncSession

from tradingtool.clients.brokers.base import BaseBroker
from tradingtool.db import get_session
from tradingtool.services.market_data_service import ingest_market_data
from tradingtool.settings import Settings, get_settings

logger = logging.getLogger(__name__)


BrokerFactory = Callable[[Literal["paper", "live"]], BaseBroker]


async def universe_for_market(
    *,
    session: AsyncSession,
    market_code: str,
) -> list[str]:
    """Sorted ticker list from `market_universe` for `market_code`.

    Empty list = nothing to ingest. The ingest job skips with a
    `ingest_job_skip_empty_universe` log line in that case.
    """
    from tradingtool.services import market_universe_service

    return await market_universe_service.get_universe(session, market_code)


async def ingest_market_data_job(
    *,
    market_code: str,
    asof: date | None = None,
    session: AsyncSession | None = None,
    broker_factory: BrokerFactory | None = None,
    settings: Settings | None = None,
) -> int:
    """Pull bars for `market_code` on `asof` and upsert into market_data_daily."""
    s = settings or get_settings()
    asof_today = asof or datetime.now(UTC).date()

    if session is not None:
        return await _run(
            market_code=market_code,
            asof=asof_today,
            session=session,
            broker_factory=broker_factory or _default_broker_factory(s),
        )
    async with get_session() as new_session:
        rowcount = await _run(
            market_code=market_code,
            asof=asof_today,
            session=new_session,
            broker_factory=broker_factory or _default_broker_factory(s),
        )
        await new_session.commit()
        return rowcount


async def _run(
    *,
    market_code: str,
    asof: date,
    session: AsyncSession,
    broker_factory: BrokerFactory,
) -> int:
    tickers = await universe_for_market(session=session, market_code=market_code)
    if not tickers:
        logger.info(
            "ingest_job_skip_empty_universe market=%s asof=%s",
            market_code,
            asof,
        )
        return 0
    broker = broker_factory("paper")
    try:
        rowcount = await ingest_market_data(
            broker=broker,
            session=session,
            market_code=market_code,
            tickers=tickers,
            start=asof,
            end=asof,
        )
    finally:
        await broker.close()
    logger.info(
        "ingest_job_ok market=%s asof=%s tickers=%d rows=%d",
        market_code,
        asof,
        len(tickers),
        rowcount,
    )
    return rowcount


def _default_broker_factory(settings: Settings) -> BrokerFactory:
    from tradingtool.clients.brokers.alpaca import AlpacaBroker

    def _make(mode: Literal["paper", "live"]) -> BaseBroker:
        return AlpacaBroker(mode=mode, settings=settings)

    return _make
