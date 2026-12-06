"""Backtests value objects for /backtests/* endpoints."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Any

from pydantic import BaseModel, ConfigDict


class BacktestRunSummary(BaseModel):
    model_config = ConfigDict(frozen=True)

    id: int
    strategy_name: str
    start_date: date
    end_date: date
    initial_equity: Decimal
    run_at: datetime
    total_return: float | None
    sharpe: float | None
    max_drawdown: float | None


class BacktestRunDetail(BaseModel):
    model_config = ConfigDict(frozen=True)

    id: int
    strategy_name: str
    start_date: date
    end_date: date
    initial_equity: Decimal
    run_at: datetime
    equity_curve: dict[str, Any]
    summary: dict[str, Any]


class RunBacktestRequest(BaseModel):
    model_config = ConfigDict(frozen=True)

    strategy_name: str
    start_date: date
    end_date: date
    initial_equity: Decimal
    slippage_bps: float = 1.0
    commission_per_share: Decimal = Decimal("0.005")
