"""Strategy listing + detail value objects for /strategies/* endpoints."""

from __future__ import annotations

from datetime import date as _date
from datetime import datetime
from decimal import Decimal
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict

StrategyMode = Literal["paper", "live"]
StrategyStatus = Literal["enabled", "halted", "draft"]
ActivityKind = Literal["signal", "order", "fill"]


class StrategyListItem(BaseModel):
    model_config = ConfigDict(frozen=True)

    name: str
    mode: StrategyMode
    status: StrategyStatus
    markets: list[str]
    capital_allocated: Decimal
    capital_currency: str
    equity: Decimal | None
    pnl_today: Decimal | None
    pnl_all_time: Decimal | None
    sharpe: float | None
    max_drawdown: float | None
    last_signal_at: datetime | None


class StrategyDetail(BaseModel):
    model_config = ConfigDict(frozen=True)

    name: str
    mode: StrategyMode
    status: StrategyStatus
    markets: list[str]
    capital_allocated: Decimal
    capital_currency: str
    config: dict[str, Any]
    promotion_criteria: dict[str, Any]
    created_at: datetime
    updated_at: datetime


class StrategyEquityRow(BaseModel):
    model_config = ConfigDict(frozen=True)

    asof: _date
    equity: Decimal
    drawdown: float


class StrategyEquityOverlay(BaseModel):
    model_config = ConfigDict(frozen=True)

    live: list[StrategyEquityRow]
    paper: list[StrategyEquityRow]


class StrategyPositionRow(BaseModel):
    model_config = ConfigDict(frozen=True)

    market: str
    ticker: str
    qty: Decimal
    avg_cost: Decimal
    last_price: Decimal | None
    market_value: Decimal | None
    currency: str


class StrategyActivityItem(BaseModel):
    model_config = ConfigDict(frozen=True)

    kind: ActivityKind
    at: datetime
    asof: _date | None = None
    summary: str
    detail: dict[str, Any]


class StrategyCriterionResult(BaseModel):
    model_config = ConfigDict(frozen=True)

    name: str
    threshold: float | int
    actual: float | int | None
    passed: bool
    reason: str | None = None


class StrategyCriteriaResponse(BaseModel):
    model_config = ConfigDict(frozen=True)

    strategy_name: str
    evaluated_at_asof: _date
    all_passed: bool
    criteria: list[StrategyCriterionResult]


class HaltStrategyRequest(BaseModel):
    model_config = ConfigDict(frozen=True)

    reason: str
    by: str


class UnhaltStrategyRequest(BaseModel):
    model_config = ConfigDict(frozen=True)

    by: str
