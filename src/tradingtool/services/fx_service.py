"""fx_service — ingest + lookup helpers for `fx_rates_daily`.

`ingest_fx_rates` runs once per day per (base, quote) pair, idempotent on
the composite (base_ccy, quote_ccy, asof) PK.

`get_fx_rate` returns the latest rate ≤ asof, defaulting to today.
`convert_to` is the canonical conversion helper used by dashboard +
strategies to normalize per-strategy currencies into REPORTING_CURRENCY.
"""

from __future__ import annotations

import logging
from collections.abc import Iterable
from datetime import UTC, date, datetime
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from tradingtool.clients.fx.frankfurter import FrankfurterClient, FxQuote
from tradingtool.models import FxRateDaily as _FxRow

logger = logging.getLogger(__name__)


async def ingest_fx_rates(
    *,
    session: AsyncSession,
    base: str,
    quotes: Iterable[str],
    asof: date | None = None,
    client: FrankfurterClient | None = None,
) -> int:
    """Pull rates from Frankfurter + upsert into fx_rates_daily. Returns rows written."""
    target = asof or datetime.now(UTC).date()
    quotes_list = [q for q in quotes if q != base]
    if not quotes_list:
        return 0
    own = client is None
    fx = client or FrankfurterClient()
    try:
        rows = (
            await fx.on_date(asof=target, base=base, quotes=quotes_list)
            if asof
            else await fx.latest(base=base, quotes=quotes_list)
        )
    finally:
        if own:
            await fx.close()
    written = 0
    for q in rows:
        await _upsert(session=session, quote=q)
        written += 1
    logger.info(
        "fx_ingest_ok base=%s quotes=%s asof=%s rows=%d",
        base,
        quotes_list,
        target,
        written,
    )
    return written


async def _upsert(*, session: AsyncSession, quote: FxQuote) -> None:
    stmt = pg_insert(_FxRow).values(
        base_ccy=quote.base_ccy,
        quote_ccy=quote.quote_ccy,
        asof=quote.asof,
        rate=quote.rate,
    )
    stmt = stmt.on_conflict_do_update(
        index_elements=["base_ccy", "quote_ccy", "asof"],
        set_={"rate": stmt.excluded.rate},
    )
    await session.execute(stmt)


async def get_fx_rate(
    *,
    session: AsyncSession,
    base: str,
    quote: str,
    asof: date | None = None,
) -> Decimal | None:
    """Latest rate at or before `asof`. None if no row exists. base==quote → 1."""
    if base == quote:
        return Decimal("1")
    target = asof or datetime.now(UTC).date()
    stmt = (
        select(_FxRow.rate)
        .where(_FxRow.base_ccy == base)
        .where(_FxRow.quote_ccy == quote)
        .where(_FxRow.asof <= target)
        .order_by(_FxRow.asof.desc())
        .limit(1)
    )
    row = (await session.execute(stmt)).scalar_one_or_none()
    if row is not None:
        return Decimal(row)
    # Try the inverse pair.
    stmt_inv = (
        select(_FxRow.rate)
        .where(_FxRow.base_ccy == quote)
        .where(_FxRow.quote_ccy == base)
        .where(_FxRow.asof <= target)
        .order_by(_FxRow.asof.desc())
        .limit(1)
    )
    inv = (await session.execute(stmt_inv)).scalar_one_or_none()
    if inv is not None and inv != 0:
        return Decimal("1") / Decimal(inv)
    return None


async def convert_to(
    *,
    session: AsyncSession,
    amount: Decimal,
    from_ccy: str,
    to_ccy: str,
    asof: date | None = None,
) -> tuple[Decimal, bool]:
    """Convert `amount` `from_ccy` → `to_ccy`. Returns (converted, ok). ok=False
    means no rate available; caller decides whether to surface unchanged."""
    if from_ccy == to_ccy:
        return amount, True
    rate = await get_fx_rate(session=session, base=from_ccy, quote=to_ccy, asof=asof)
    if rate is None:
        return amount, False
    return amount * rate, True
