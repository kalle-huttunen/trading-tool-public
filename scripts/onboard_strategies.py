"""Onboard auto-discovered strategies into the `strategies` table AND
seed market_universe from every registered strategy's declared tickers.

Operator usage:
    docker compose exec app python scripts/onboard_strategies.py
    docker compose exec app python scripts/onboard_strategies.py --capital 25000
    docker compose exec app python scripts/onboard_strategies.py --capital 25000 --strategies dual_momentum_weekly

Run after every deploy that adds or modifies a strategy. Safe to re-run;
preserves operator-controlled fields (mode, status) and is idempotent on
the universe seed (skips already-present pairs; logs a warning on missing
markets without raising).

--capital sets capital_allocated on every onboarded paper strategy and
initializes cash_balance iff it is currently 0 (idempotent: re-runs are
safe after fills have moved the balance). Defaults to 2200 (≈ €2,000 in
USD at ~1.10 EUR/USD); pick a value that suits the strategy and sleeve
size. The amount is in the strategy's `capital_currency`, which is
inferred from `markets.currency` on first insert.

--strategies limits capital initialization to the named strategy/strategies.
Rows are still upserted for all discovered strategies; only capital seeding
is filtered.
"""

from __future__ import annotations

import argparse
import asyncio
from decimal import Decimal

from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession

from tradingtool.db import get_session
from tradingtool.models import Strategy
from tradingtool.services import cash_ledger_service, market_universe_service
from tradingtool.services.strategy_onboarding import ensure_strategy_rows
from tradingtool.strategies import list_strategies


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Onboard strategies and optionally set initial capital."
    )
    parser.add_argument(
        "--capital",
        type=str,
        default="2200",
        metavar="AMOUNT",
        help="Initial capital_allocated (and cash seed) in the strategy's "
        "capital_currency. Default: 2200 (≈ €2,000 in USD).",
    )
    parser.add_argument(
        "--strategies",
        nargs="+",
        metavar="NAME",
        default=None,
        help="Limit capital seeding to these strategy names (space-separated). "
        "All strategies are still upserted.",
    )
    return parser.parse_args()


async def onboard_strategies(
    session: AsyncSession,
    capital: Decimal,
    strategy_filter: list[str] | None = None,
) -> None:
    """Upsert all discovered strategies, then seed capital for paper strategies.

    Args:
        session:         Async SQLAlchemy session. Caller owns commit/rollback.
        capital:         Capital to allocate and seed as initial cash.
        strategy_filter: If given, limit capital seeding to these strategy names.
                         All strategy rows are upserted regardless.
    """
    # 1. Upsert all discovered strategy rows (class metadata, not capital).
    await ensure_strategy_rows(session)

    # 2. Determine which strategy names to seed with capital.
    all_names = [cls.name for cls in list_strategies()]
    if strategy_filter is not None:
        names_to_seed = [n for n in all_names if n in strategy_filter]
    else:
        names_to_seed = list(all_names)

    # 3. Set capital_allocated on those strategy rows — but ONLY if they have
    #    not yet traded (cash_balance == 0).  This matches initialize_cash's
    #    idempotency invariant: re-running onboarding on a live-trading strategy
    #    must be a complete no-op for both fields, so the two stay in sync and
    #    daily reconciliation never sees a false-positive drift.
    if names_to_seed:
        await session.execute(
            update(Strategy)
            .where(Strategy.name.in_(names_to_seed))
            .where(Strategy.cash_balance == Decimal("0"))
            .values(capital_allocated=capital)
        )
        await session.flush()

    # 4. Idempotently initialize cash_balance iff still 0.
    for name in names_to_seed:
        await cash_ledger_service.initialize_cash(
            session,
            strategy_name=name,
            capital=capital,
        )

    # 5. Seed market_universe from every registered strategy's tickers.
    await market_universe_service.seed_from_strategies(session)


async def _cli() -> None:
    args = _parse_args()
    capital = Decimal(args.capital)
    all_names = [cls.name for cls in list_strategies()]
    print(f"Discovered {len(all_names)} strategy/strategies: {sorted(all_names)}")
    async with get_session() as session:
        await onboard_strategies(session, capital=capital, strategy_filter=args.strategies)
        await session.commit()
    print(f"Onboarded {len(all_names)} strategy/strategies with capital={capital}.")


if __name__ == "__main__":
    asyncio.run(_cli())
