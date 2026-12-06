"""Persist BacktestResult into the `backtest_runs` table.

JSONB column split:
  - `backtest_runs.equity_curve` = {"points": [<EquityPoint>, ...]}
    The bulky time series gets its own column for query-friendly access.
  - `backtest_runs.summary`      = {"summary": {...}, "trades": [...], "by_year": {...}}
    Everything else.

Both serialize through Pydantic's model_dump(mode='json') so Decimals
become strings (JSONB stores them as text; we re-parse Decimal on read).
"""

from __future__ import annotations

import logging

from sqlalchemy.ext.asyncio import AsyncSession

from tradingtool.models import BacktestRun
from tradingtool.services.backtest.result import BacktestResult

logger = logging.getLogger(__name__)


async def save_backtest_result(
    *,
    session: AsyncSession,
    result: BacktestResult,
) -> int:
    """Insert one row into backtest_runs. Returns the new id.

    Caller is responsible for `session.commit()`.
    """
    blob = result.model_dump(mode="json")
    row = BacktestRun(
        strategy_name=result.strategy_name,
        config_hash=result.config_hash,
        start_date=result.start,
        end_date=result.end,
        initial_equity=result.initial_equity,
        equity_curve={"points": blob["equity_curve"]},
        summary={
            "summary": blob["summary"],
            "trades": blob["trades"],
            "by_year": blob["by_year"],
            "slippage_bps": blob["slippage_bps"],
            "commission_per_share": blob["commission_per_share"],
        },
    )
    session.add(row)
    await session.flush()
    logger.info(
        "backtest_saved id=%s strategy=%s start=%s end=%s",
        row.id,
        result.strategy_name,
        result.start.isoformat(),
        result.end.isoformat(),
    )
    return row.id
