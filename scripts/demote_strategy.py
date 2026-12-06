"""Demote a live strategy back to paper.

Operator usage:
    docker compose exec app python scripts/demote_strategy.py \\
        --strategy dual_momentum_weekly --by ops --reason "drift threshold breached"

Writes a demotion entry to strategy_promotion_log + flips mode='paper'.
Open positions are NOT auto-closed (operator decides).
"""

from __future__ import annotations

import argparse
import asyncio
import sys

from tradingtool.db import get_session
from tradingtool.services.promotion_service import PromotionError, demote_strategy


async def main() -> int:
    parser = argparse.ArgumentParser(description="Demote a live strategy to paper.")
    parser.add_argument("--strategy", required=True, help="Strategy name.")
    parser.add_argument("--by", required=True, help="Operator id for the audit log.")
    parser.add_argument(
        "--reason",
        required=True,
        help="Why this is being demoted (free-form, stored in the log).",
    )
    parser.add_argument(
        "--close-positions",
        action="store_true",
        help="Zero out every live position before flipping mode (audited).",
    )
    args = parser.parse_args()

    print(f"Demoting strategy={args.strategy} by={args.by} reason={args.reason!r}")
    async with get_session() as session:
        try:
            await demote_strategy(
                session=session,
                strategy_name=args.strategy,
                performed_by=args.by,
                reason=args.reason,
                close_positions=args.close_positions,
            )
        except PromotionError as exc:
            await session.rollback()
            print(f"Demotion FAILED: {exc}", file=sys.stderr)
            return 3
        await session.commit()
    print(f"Demotion OK — {args.strategy} is now paper.")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
