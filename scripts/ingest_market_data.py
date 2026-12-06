"""Ingest daily OHLCV bars from Alpaca into market_data_daily.

Operator usage:
    docker compose exec app python scripts/ingest_market_data.py \\
        --market US --start 2025-01-01 --end 2025-12-31 \\
        --tickers SPY,QQQ,EFA,EEM,TLT,GLD,IWM,SHY

The data API is the same regardless of paper / live, but the trading
base URL flips with --mode. Default is `paper` (read-only data access
works with paper credentials).
"""

from __future__ import annotations

import argparse
import asyncio
from datetime import date

from tradingtool.clients.brokers.alpaca import AlpacaBroker
from tradingtool.db import get_session
from tradingtool.services.market_data_service import ingest_market_data


def _parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--market", required=True, help="Market code (e.g. US)")
    p.add_argument("--start", required=True, type=date.fromisoformat, help="YYYY-MM-DD")
    p.add_argument("--end", required=True, type=date.fromisoformat, help="YYYY-MM-DD")
    p.add_argument(
        "--tickers",
        required=True,
        help="Comma-separated tickers (e.g. SPY,QQQ,EFA)",
    )
    p.add_argument(
        "--mode",
        choices=["paper", "live"],
        default="paper",
        help="Which Alpaca trading base URL to authenticate against (data path is identical).",
    )
    return p.parse_args()


async def main() -> None:
    args = _parse_args()
    tickers = [t.strip().upper() for t in args.tickers.split(",") if t.strip()]
    if not tickers:
        raise SystemExit("--tickers cannot be empty")

    async with AlpacaBroker(mode=args.mode) as broker, get_session() as session:
        count = await ingest_market_data(
            broker=broker,
            session=session,
            market_code=args.market,
            tickers=tickers,
            start=args.start,
            end=args.end,
        )
        await session.commit()
    print(
        f"Ingested {count} bar(s) for {len(tickers)} ticker(s) "
        f"in market {args.market} ({args.start} → {args.end})."
    )


if __name__ == "__main__":
    asyncio.run(main())
