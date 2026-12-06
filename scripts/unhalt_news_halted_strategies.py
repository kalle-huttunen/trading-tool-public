"""One-shot rollout helper: unhalt strategies whose halt was the v1 news layer.

Before Plan 19, news_action_service halted the entire strategy on any
matching news event.  After the migration to per-ticker quarantines
(migration 0007) the strategy-halt path is gone, but any strategies that
were halted by the v1 flow may still have status='halted'.

This script is intentionally conservative: it does NOT try to identify
which halts were news-driven (the Strategy model carries no halt_reason
column).  Instead it prints all currently-halted strategies and exits with
a non-zero count so the operator can decide which to unhalt manually via the
UI, or re-run with --yes to unhalt every halted strategy.

Idempotent: strategies that are already enabled are left alone.

Usage:
    # Dry-run (default) — print halted strategies, exit 0
    docker compose exec -T app python scripts/unhalt_news_halted_strategies.py

    # Live run — unhalt every halted strategy
    docker compose exec -T app python scripts/unhalt_news_halted_strategies.py --yes
"""

from __future__ import annotations

import asyncio
import logging
import sys

from sqlalchemy import select

from tradingtool.db import get_session
from tradingtool.models import Strategy
from tradingtool.services.strategies_service import (
    StrategyStateError,
    unhalt_strategy,
)

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
logger = logging.getLogger(__name__)


async def main(*, dry_run: bool) -> int:
    async with get_session() as session:
        stmt = select(Strategy).where(Strategy.status == "halted")
        rows = (await session.execute(stmt)).scalars().all()

        if not rows:
            logger.info("unhalt_news_halted no_candidates")
            return 0

        if dry_run:
            logger.info(
                "unhalt_news_halted DRY_RUN found=%d strategies (re-run with --yes to unhalt)",
                len(rows),
            )
            for s in rows:
                logger.info("  halted strategy=%s mode=%s", s.name, s.mode)
            return len(rows)

        unhalted = 0
        for s in rows:
            try:
                await unhalt_strategy(
                    session=session,
                    strategy_name=s.name,
                    by="system:rollout",
                )
                logger.warning(
                    "unhalt_news_halted strategy=%s rolled_out",
                    s.name,
                )
                unhalted += 1
            except StrategyStateError as exc:
                logger.error("unhalt_news_halted strategy=%s error=%s", s.name, exc)

        await session.commit()
        logger.info("unhalt_news_halted done unhalted=%d", unhalted)
        return unhalted


if __name__ == "__main__":
    dry_run = "--yes" not in sys.argv
    raise SystemExit(asyncio.run(main(dry_run=dry_run)))
