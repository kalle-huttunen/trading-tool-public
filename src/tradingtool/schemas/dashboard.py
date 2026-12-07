"""Dashboard value objects — frozen Pydantic models for /dashboard/summary."""

from __future__ import annotations

from datetime import date as _date
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict

AlertKind = Literal[
    "strategy_halted",
    "system_kill_engaged",
    "news_action",  # legacy v1 — kept while legacy news_events rows render
    "ticker_quarantined",  # v2 per-ticker quarantine
]


class DashboardEquityPoint(BaseModel):
    model_config = ConfigDict(frozen=True)

    asof: _date
    equity_live: Decimal
    equity_paper: Decimal
    cash_live: Decimal = Decimal("0")
    cash_paper: Decimal = Decimal("0")


class DashboardTotals(BaseModel):
    model_config = ConfigDict(frozen=True)

    total_equity: Decimal
    total_equity_live: Decimal
    total_equity_paper: Decimal
    total_cash: Decimal = Decimal("0")
    total_cash_live: Decimal = Decimal("0")
    total_cash_paper: Decimal = Decimal("0")
    pnl_today_live: Decimal
    pnl_30d: Decimal
    max_drawdown_30d: float


class StrategyCard(BaseModel):
    model_config = ConfigDict(frozen=True)

    name: str
    mode: Literal["paper", "live"]
    status: Literal["enabled", "halted", "draft"]
    market: str
    capital_allocated: Decimal
    capital_currency: str
    cash: Decimal | None = None
    equity: Decimal | None
    pnl_today: Decimal | None
    pnl_30d: Decimal | None
    drawdown: float | None
    sparkline: list[float] = []
    is_paper_twin: bool = False
    halted_reason: str | None = None


class DashboardAlert(BaseModel):
    model_config = ConfigDict(frozen=True)

    kind: AlertKind
    title: str
    detail: str
    strategy_name: str | None = None
    url: str = ""


class DashboardSummary(BaseModel):
    model_config = ConfigDict(frozen=True)

    asof: _date
    window_days: int = 30
    currency: str = "USD"
    fx_converted: bool
    totals: DashboardTotals
    equity_curve: list[DashboardEquityPoint]
    strategies: list[StrategyCard]
    alerts: list[DashboardAlert]
