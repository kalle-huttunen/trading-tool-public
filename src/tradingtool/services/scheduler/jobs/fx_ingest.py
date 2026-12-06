"""fx_ingest_job — daily FX rate refresh against reporting currency."""

from __future__ import annotations

import logging

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from tradingtool.db import get_session
from tradingtool.models import Market as _MarketRow
from tradingtool.services.fx_service import ingest_fx_rates
from tradingtool.settings import get_settings

logger = logging.getLogger(__name__)


async def fx_ingest_job(*, session: AsyncSession | None = None) -> int:
    """Ingest FX rates for every distinct market currency vs REPORTING_CURRENCY."""
    if session is not None:
        return await _run(session=session)
    async with get_session() as new_session:
        n = await _run(session=new_session)
        await new_session.commit()
        return n


async def _run(*, session: AsyncSession) -> int:
    reporting = get_settings().reporting_currency
    ccys_stmt = select(_MarketRow.currency).distinct()
    quotes = {c for (c,) in (await session.execute(ccys_stmt)).all() if c != reporting}
    if not quotes:
        logger.info("fx_ingest_skip reason=no_quote_currencies_distinct_from=%s", reporting)
        return 0
    return await ingest_fx_rates(session=session, base=reporting, quotes=list(quotes))
