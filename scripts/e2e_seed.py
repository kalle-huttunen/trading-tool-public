"""e2e_seed — idempotent seed for the Playwright test database.

Run before the Playwright suite starts. Targets `tradingtool_e2e`
exclusively — raises if POSTGRES_DB is anything else, as a safety
guard against accidental dev-DB pollution.

Effects:
  - alembic upgrade head
  - markets: insert 'US' if missing
  - strategies: insert dual_momentum_weekly (paper, enabled, $10k cash
    anchored to now) if missing
  - market_universe: insert 8 standard tickers if missing
  - daily_snapshots: insert one row for today's date with non-zero
    cash + equity if missing

All idempotent — re-running on a partially-seeded DB is a no-op.
"""

from __future__ import annotations

import asyncio
import os
import subprocess
import sys
from datetime import UTC, date, datetime
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert

from tradingtool.db import get_session
from tradingtool.models import (
    DailySnapshot,
    Market,
    MarketUniverse,
    Strategy,
)

UNIVERSE_TICKERS = ["SPY", "QQQ", "EFA", "EEM", "IWM", "GLD", "SHY", "TLT"]


def _assert_test_db() -> None:
    db = os.environ.get("POSTGRES_DB", "")
    if db != "tradingtool_e2e":
        raise SystemExit(f"refusing to seed: POSTGRES_DB={db!r} (expected 'tradingtool_e2e')")


def _alembic_upgrade() -> None:
    """Run alembic upgrade head against the test DB."""
    result = subprocess.run(
        [".venv/bin/alembic", "upgrade", "head"],
        env={**os.environ},
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        print("alembic_upgrade_failed", result.stderr, file=sys.stderr)
        raise SystemExit(1)
    print("alembic_upgrade_ok")


async def _seed_market(session) -> None:
    stmt = (
        pg_insert(Market)
        .values(
            code="US",
            timezone="America/New_York",
            currency="USD",
            calendar="NYSE",
            broker_binding="alpaca",
        )
        .on_conflict_do_nothing(index_elements=["code"])
    )
    await session.execute(stmt)


async def _seed_strategy(session) -> None:
    existing = (
        await session.execute(select(Strategy).where(Strategy.name == "dual_momentum_weekly"))
    ).scalar_one_or_none()
    if existing is not None:
        return  # already seeded; preserve state
    session.add(
        Strategy(
            name="dual_momentum_weekly",
            markets=["US"],
            mode="paper",
            status="enabled",
            capital_allocated=Decimal("10000"),
            capital_currency="USD",
            cash_balance=Decimal("10000"),
            cash_anchor_at=datetime.now(UTC),
            config={},
        )
    )


async def _seed_universe(session) -> None:
    for ticker in UNIVERSE_TICKERS:
        stmt = (
            pg_insert(MarketUniverse)
            .values(
                market_code="US",
                ticker=ticker,
                created_by="system:e2e_seed",
            )
            .on_conflict_do_nothing(index_elements=["market_code", "ticker"])
        )
        await session.execute(stmt)


async def _seed_snapshot(session) -> None:
    today = date.today()
    existing = (
        await session.execute(
            select(DailySnapshot).where(
                DailySnapshot.strategy_name == "dual_momentum_weekly",
                DailySnapshot.asof == today,
            )
        )
    ).scalar_one_or_none()
    if existing is not None:
        return
    session.add(
        DailySnapshot(
            strategy_name="dual_momentum_weekly",
            market_code="US",
            mode="paper",
            asof=today,
            equity=Decimal("10114.0000"),
            cash=Decimal("4213.0000"),
            pnl_day=Decimal("8.0000"),
            pnl_cumulative=Decimal("114.0000"),
            drawdown=Decimal("-0.012000"),
            positions_snapshot={},
        )
    )


async def main() -> None:
    _assert_test_db()
    _alembic_upgrade()
    async with get_session() as session:
        await _seed_market(session)
        await _seed_strategy(session)
        await _seed_universe(session)
        await _seed_snapshot(session)
        await session.commit()
    print("e2e_seed_ok db=tradingtool_e2e")


if __name__ == "__main__":
    asyncio.run(main())
