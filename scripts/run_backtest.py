"""Run a backtest of a registered strategy and save it to `backtest_runs`.

Operator usage:
    docker compose exec app python scripts/run_backtest.py \\
        --strategy dual_momentum_weekly \\
        --start 2024-01-01 --end 2025-01-01 \\
        --equity 10000 --slippage-bps 5 --commission-per-share 0
"""

from __future__ import annotations

import argparse
import asyncio
from datetime import date
from decimal import Decimal

from tradingtool.db import get_session
from tradingtool.services.backtest import (
    DBMarketDataSource,
    run_backtest,
    save_backtest_result,
)
from tradingtool.strategies import get_strategy


def _parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--strategy", required=True, help="Registered strategy name")
    p.add_argument("--start", required=True, type=date.fromisoformat, help="YYYY-MM-DD")
    p.add_argument("--end", required=True, type=date.fromisoformat, help="YYYY-MM-DD")
    p.add_argument("--equity", required=True, type=Decimal, help="Initial equity")
    p.add_argument("--slippage-bps", type=float, default=5.0)
    p.add_argument("--commission-per-share", type=Decimal, default=Decimal("0"))
    return p.parse_args()


async def main() -> None:
    args = _parse_args()
    strategy_cls = get_strategy(args.strategy)
    strategy = strategy_cls()
    async with get_session() as session:
        market_data = DBMarketDataSource(session=session)
        result = await run_backtest(
            strategy=strategy,
            start=args.start,
            end=args.end,
            initial_equity=args.equity,
            market_data=market_data,
            slippage_bps=args.slippage_bps,
            commission_per_share=args.commission_per_share,
        )
        backtest_id = await save_backtest_result(session=session, result=result)
        await session.commit()
    print(
        f"Backtest saved — id={backtest_id} strategy={args.strategy} "
        f"window={args.start}→{args.end} "
        f"total_return={result.summary.total_return:.4f} "
        f"sharpe={result.summary.sharpe:.2f} "
        f"max_dd={result.summary.max_drawdown:.4f}"
    )


if __name__ == "__main__":
    asyncio.run(main())
