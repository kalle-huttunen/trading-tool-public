"""Market-data ingest orchestrator.

Pulls historical OHLCV from a broker and writes into `market_data_daily`.
Idempotent: re-running for an overlapping window heals upstream
corrections instead of erroring out.

Implementation note: uses Postgres `INSERT ... ON CONFLICT (market_code,
ticker, asof) DO UPDATE` so the operation is a single round-trip per
ingest batch. Pure-SQLAlchemy `session.merge` would be O(N) round-trips
and 10x slower for full-universe ingests.
"""

from __future__ import annotations

import logging
from datetime import date
from typing import Any

from sqlalchemy import func
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from tradingtool.clients.brokers.base import BaseBroker
from tradingtool.models import MarketDataDaily

logger = logging.getLogger(__name__)


async def ingest_market_data(
    *,
    broker: BaseBroker,
    session: AsyncSession,
    market_code: str,
    tickers: list[str],
    start: date,
    end: date,
) -> int:
    """Pull daily bars from `broker` and upsert into market_data_daily.

    Args:
        broker: any BaseBroker (typically AlpacaBroker).
        session: open AsyncSession; the caller commits.
        market_code: e.g. "US" — must already exist in `markets`.
        tickers: subset to fetch.
        start: first session date (inclusive).
        end: last session date (inclusive).

    Returns: number of rows affected (inserts + updates).

    Idempotency: ON CONFLICT DO UPDATE on the (market_code, ticker, asof)
    PK. Re-runs heal data drift; `ingested_at` is refreshed.

    Out of scope: corporate actions (split_coef / dividend) — those are
    populated by a separate ingest in a later plan and left at their
    server defaults (1 and 0) here.
    """
    bars = await broker.historical_bars(tickers, start, end)
    if not bars:
        logger.info(
            "ingest_market_data_empty market=%s tickers=%d start=%s end=%s",
            market_code,
            len(tickers),
            start.isoformat(),
            end.isoformat(),
        )
        return 0

    rows: list[dict[str, Any]] = [
        {
            "market_code": market_code,
            "ticker": bar.ticker,
            "asof": bar.asof,
            "open": bar.open,
            "high": bar.high,
            "low": bar.low,
            "close": bar.close,
            "volume": bar.volume,
        }
        for bar in bars
    ]

    stmt = pg_insert(MarketDataDaily).values(rows)
    stmt = stmt.on_conflict_do_update(
        index_elements=["market_code", "ticker", "asof"],
        set_={
            "open": stmt.excluded.open,
            "high": stmt.excluded.high,
            "low": stmt.excluded.low,
            "close": stmt.excluded.close,
            "volume": stmt.excluded.volume,
            "ingested_at": func.now(),
        },
    )
    result = await session.execute(stmt)
    await session.flush()
    # Result is typed as Result[Any] but for INSERT it's a CursorResult with .rowcount.
    rowcount: int = getattr(result, "rowcount", 0) or 0
    logger.info(
        "ingest_market_data_ok market=%s tickers=%d rows=%d start=%s end=%s",
        market_code,
        len(tickers),
        rowcount,
        start.isoformat(),
        end.isoformat(),
    )
    return rowcount
