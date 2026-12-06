"""quarantine_sweep_job — daily 00:10 UTC retention sweep.

Deletes ticker_quarantines rows whose expires_at < now() - 30d. Keeps
recently-expired rows visible to the StrategyDetail "recent" UI for
context. Returns the number of rows deleted (for logs + tests).
"""

from __future__ import annotations

import logging
from datetime import UTC, datetime, timedelta

from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncSession

from tradingtool.db import get_session
from tradingtool.models import TickerQuarantine

logger = logging.getLogger(__name__)

_RETENTION = timedelta(days=30)


async def quarantine_sweep_job(
    *,
    session: AsyncSession | None = None,
) -> int:
    """Delete quarantine rows older than the retention window.

    Returns the number deleted. The job is idempotent and cheap; running
    it more often than daily is fine but unnecessary.
    """
    if session is not None:
        return await _run(session=session)
    async with get_session() as new_session:
        n = await _run(session=new_session)
        await new_session.commit()
        return n


async def _run(*, session: AsyncSession) -> int:
    cutoff = datetime.now(UTC) - _RETENTION
    stmt = (
        delete(TickerQuarantine)
        .where(TickerQuarantine.expires_at < cutoff)
        .returning(TickerQuarantine.id)
    )
    result = await session.execute(stmt)
    deleted = len(result.fetchall())
    if deleted:
        logger.info("quarantine_sweep deleted=%d cutoff=%s", deleted, cutoff)
    return deleted
