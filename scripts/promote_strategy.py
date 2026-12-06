"""Promote a paper strategy to live.

Operator usage:
    docker compose exec app python scripts/promote_strategy.py \\
        --strategy dual_momentum_weekly --capital 5000 --by ops [--force]

Atomic: writes the promotion log + flips mode='live' + spawns the paper
twin row in one transaction. Refuses promotion if PromotionCriteria fail
unless --force is passed (audited in the log).
"""

from __future__ import annotations

import argparse
import asyncio
import sys
from decimal import Decimal

from tradingtool.db import get_session
from tradingtool.services.promotion_service import (
    PromotionCriteriaNotMet,
    PromotionError,
    promote_strategy,
)


async def main() -> int:
    parser = argparse.ArgumentParser(description="Promote a paper strategy to live.")
    parser.add_argument("--strategy", required=True, help="Strategy name.")
    parser.add_argument(
        "--capital",
        required=True,
        type=Decimal,
        help="Capital allocated in EUR.",
    )
    parser.add_argument("--by", required=True, help="Operator id for the audit log.")
    parser.add_argument(
        "--force",
        action="store_true",
        help="Bypass PromotionCriteria checks (audited in log).",
    )
    args = parser.parse_args()

    print(
        f"Promoting strategy={args.strategy} capital={args.capital} by={args.by} force={args.force}"
    )
    async with get_session() as session:
        try:
            await promote_strategy(
                session=session,
                strategy_name=args.strategy,
                capital_eur=args.capital,
                performed_by=args.by,
                force=args.force,
            )
        except PromotionCriteriaNotMet as exc:
            await session.rollback()
            print("Promotion REJECTED — criteria not met:", file=sys.stderr)
            for c in exc.evaluation.criteria:
                marker = "ok" if c.passed else "FAIL"
                print(
                    f"  [{marker}] {c.name}: actual={c.actual} threshold={c.threshold} "
                    f"reason={c.reason}",
                    file=sys.stderr,
                )
            print("Re-run with --force to override (audited).", file=sys.stderr)
            return 2
        except PromotionError as exc:
            await session.rollback()
            print(f"Promotion FAILED: {exc}", file=sys.stderr)
            return 3
        await session.commit()
    print(f"Promotion OK — {args.strategy} is now live.")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
