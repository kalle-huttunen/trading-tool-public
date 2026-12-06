"""Run a single execution tick for a registered strategy.

Loads the strategy + current positions, generates signals against
market_data_daily, applies risk caps, runs pre-trade checks, and submits
to the broker (paper mode unless promoted to live).

Operator usage:
    docker compose exec app python scripts/run_strategy_tick.py \\
        --strategy dual_momentum_weekly --asof 2025-07-04
"""

from __future__ import annotations

import argparse
import asyncio
from datetime import date

from tradingtool.clients.brokers.alpaca import AlpacaBroker
from tradingtool.db import get_session
from tradingtool.services.backtest.data_source import DBMarketDataSource
from tradingtool.services.execution_engine import execute_strategy_tick
from tradingtool.settings import get_settings
from tradingtool.strategies import get_strategy


def _parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--strategy", required=True, help="Registered strategy name")
    p.add_argument(
        "--asof",
        required=True,
        type=date.fromisoformat,
        help="Tick date (YYYY-MM-DD)",
    )
    return p.parse_args()


async def main() -> None:
    args = _parse_args()
    strategy_cls = get_strategy(args.strategy)
    strategy = strategy_cls()
    settings = get_settings()

    async with AlpacaBroker(mode="paper") as broker, get_session() as session:
        market_data = DBMarketDataSource(session=session)
        orders = await execute_strategy_tick(
            strategy=strategy,
            asof=args.asof,
            session=session,
            broker=broker,
            market_data=market_data,
            settings=settings,
        )
        await session.commit()
    print(
        f"Tick complete — strategy={args.strategy} asof={args.asof} "
        f"orders={len(orders)} "
        f"open={sum(1 for o in orders if o.status == 'open')} "
        f"rejected={sum(1 for o in orders if o.status == 'rejected')} "
        f"failed={sum(1 for o in orders if o.status == 'failed')}"
    )


if __name__ == "__main__":
    asyncio.run(main())
