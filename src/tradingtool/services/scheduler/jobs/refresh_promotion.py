"""refresh_promotion_status_job — daily cadence evaluation of every paper strategy.

Reads `evaluate_promotion_criteria` for every non-twin paper strategy and logs
the result. Plan 11 surfaces evaluations on demand via the Promotion Center;
this job ensures the most recent evaluation is logged daily so an operator
auditing the Promotion Center later has timeline context.
"""

from __future__ import annotations

import logging

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from tradingtool.db import get_session
from tradingtool.models import Strategy as _StrategyRow
from tradingtool.services.promotion_service import evaluate_promotion_criteria
from tradingtool.strategies import resolve_strategy_class

logger = logging.getLogger(__name__)


async def refresh_promotion_status_job(*, session: AsyncSession | None = None) -> int:
    """Evaluate every paper, non-twin, registered strategy. Returns evaluated count."""
    if session is not None:
        return await _run(session=session)
    async with get_session() as new_session:
        n = await _run(session=new_session)
        await new_session.commit()
        return n


async def _run(*, session: AsyncSession) -> int:
    stmt = select(_StrategyRow).where(_StrategyRow.mode == "paper").order_by(_StrategyRow.name)
    rows = list((await session.execute(stmt)).scalars().all())
    evaluated = 0
    for row in rows:
        if row.name.endswith("_paper_twin"):
            continue
        try:
            resolve_strategy_class(row.name)
        except KeyError:
            continue
        evaluation = await evaluate_promotion_criteria(session=session, strategy_name=row.name)
        evaluated += 1
        logger.info(
            "refresh_promotion_status strategy=%s all_passed=%s",
            row.name,
            evaluation.all_passed,
        )
    return evaluated
