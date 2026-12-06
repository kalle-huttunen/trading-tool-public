"""BacktestResult value objects.

Wire format for the `backtest_runs` table. The engine produces a
BacktestResult; persistence serializes it via model_dump(mode='json')
into the JSONB columns. Frozen so the result can be safely shared
across reads after the engine returns.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict


class EquityPoint(BaseModel):
    """One daily snapshot of strategy equity during a backtest."""

    model_config = ConfigDict(frozen=True)

    asof: date
    equity: Decimal
    cash: Decimal
    pnl_day: Decimal
    pnl_cum: Decimal
    drawdown: float  # negative fraction; 0.0 at all-time high


class Trade(BaseModel):
    """A round-trip in one ticker. May be open at backtest end (exit_* None)."""

    model_config = ConfigDict(frozen=True)

    ticker: str
    entry_date: date
    entry_price: Decimal
    qty: Decimal
    side: Literal["long", "short"]
    exit_date: date | None
    exit_price: Decimal | None
    pnl: Decimal | None
    fees: Decimal


class BacktestSummary(BaseModel):
    """Aggregate stats per spec section 11.4."""

    model_config = ConfigDict(frozen=True)

    initial_equity: Decimal
    final_equity: Decimal
    total_return: float
    annualized_return: float
    sharpe: float
    sortino: float
    calmar: float
    max_drawdown: float
    max_drawdown_duration_days: int
    win_rate: float
    avg_win: float
    avg_loss: float
    avg_gross_exposure: float
    turnover: float
    total_fees: Decimal


class BacktestResult(BaseModel):
    """Full backtest output. Persisted as one row in `backtest_runs` —
    the engine's deterministic, reproducible payload.

    Serialization: model_dump(mode='json') produces JSON-friendly
    primitives (Decimal → str, date → ISO string). Persistence splits
    the blob across `backtest_runs.equity_curve` (the time series) and
    `backtest_runs.summary` (everything else); see Task 7.
    """

    model_config = ConfigDict(frozen=True)

    strategy_name: str
    start: date
    end: date
    initial_equity: Decimal
    slippage_bps: float
    commission_per_share: Decimal
    config_hash: str

    equity_curve: list[EquityPoint]
    trades: list[Trade]
    summary: BacktestSummary
    by_year: dict[str, dict[str, Any]]
