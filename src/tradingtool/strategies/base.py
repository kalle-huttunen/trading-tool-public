"""Strategy plugin contract.

This module defines the vocabulary every strategy declares:
  - Cadence: when the strategy ticks (the scheduler invokes it)
  - RiskConfig: per-strategy caps (single-name, sector, leverage, daily-loss)
  - PromotionCriteria: thresholds for paper → live promotion
  - BaseStrategy: the ABC every strategy subclasses (added in Task 3)

The dual_momentum_weekly reference strategy (Task 6) is the first occupant.
"""

from __future__ import annotations

from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field


class Cadence(StrEnum):
    """When a strategy ticks. Driven by the scheduler (Plan 6) against
    the strategy's market calendar."""

    DAILY_AFTER_CLOSE = "daily_after_close"
    WEEKLY_FRIDAY_CLOSE = "weekly_friday_close"
    MONTHLY_FIRST_BDAY = "monthly_first_bday"
    INTRADAY_15MIN = "intraday_15min"


class RiskConfig(BaseModel):
    """Per-strategy risk caps. System-level caps in `settings` override
    (i.e., apply the stricter of system + per-strategy). See spec
    section 7.1."""

    model_config = ConfigDict(frozen=True)

    max_position_pct: float = Field(default=0.25, ge=0.0, le=1.0)
    max_sector_pct: float = Field(default=0.50, ge=0.0, le=1.0)
    max_gross_exposure: float = Field(default=1.0, ge=0.0)
    max_daily_loss_pct: float = Field(default=0.03, ge=0.0, le=1.0)


class PromotionCriteria(BaseModel):
    """Thresholds a paper-mode strategy must clear before the Promotion
    Center will enable the "Promote to live" button. See spec section
    7.2 — there is no override; criteria are tightened by editing code,
    never bypassed at runtime."""

    model_config = ConfigDict(frozen=True)

    min_paper_days: int = Field(default=90, ge=0)
    min_sharpe: float = Field(default=1.0)
    max_drawdown: float = Field(default=0.15, ge=0.0, le=1.0)
    min_signal_match: float = Field(default=0.95, ge=0.0, le=1.0)
    max_paper_vs_backtest_pnl_drift: float = Field(default=0.20, ge=0.0)


class DriftThresholds(BaseModel):
    """Per-strategy drift halt thresholds. Used by `drift_check_job` to decide
    whether to auto-halt a live strategy. Defaults match the v1 global constants.

    `min_signal_match`: a strategy is halted if `signal_match_pct < threshold`.
    `max_pnl_gap_pct`: a strategy is halted if `abs(pnl_gap_pct) > threshold`.
    `max_fill_price_diff_bps`: not currently a halt trigger; logged for review."""

    model_config = ConfigDict(frozen=True)

    min_signal_match: float = Field(default=1.0, ge=0.0, le=1.0)
    max_pnl_gap_pct: float = Field(default=0.05, ge=0.0)
    max_fill_price_diff_bps: float = Field(default=10.0, ge=0.0)


# ============================================================================
# BaseStrategy ABC
# ============================================================================
from abc import ABC, abstractmethod  # noqa: E402
from collections.abc import Callable  # noqa: E402
from datetime import date  # noqa: E402
from typing import ClassVar  # noqa: E402

import pandas as pd  # noqa: E402

from tradingtool.schemas import Position, Signal  # noqa: E402

# A universe can be a static list of tickers or a callable returning one
# (for dynamic universes like "top 100 S&P 500 by liquidity"). v1 strategies
# use the static form; the callable variant is reserved for a future plan.
type UniverseFn = Callable[[date], list[str]]


class BaseStrategy(ABC):
    """The plugin contract every strategy implements.

    Strategies are pure functions of (asof, history, current_positions).
    No instance state (no `__init__` overrides), no side effects, no broker
    calls. The execution engine (Plan 5) translates returned signals into
    orders; the backtest engine (Plan 4) reuses the same `generate_signals`
    method against historical bars.

    Class-level attributes (read by auto-discovery + onboarding):
      `name`: unique key. Used as the `strategies.name` PK. Convention is
              snake_case matching the filename (e.g., dual_momentum_weekly.py
              declares name="dual_momentum_weekly").
      `markets`: list of market codes this strategy trades (default: ["US"]).
                 v1 uses string codes — see plan's "Notes on spec deviations".
      `cadence`: when the scheduler invokes it.
      `universe`: tickers the strategy may trade (subset of the market's
                  system universe). Static list[str] for v1; UniverseFn
                  reserved for a future plan.
      `lookback_bars`: how many historical daily bars to feed in. The
                       scheduler / backtest engine slices `market_data_daily`
                       to this depth.
      `risk`: per-strategy RiskConfig (system caps may apply additionally).
      `promotion_criteria`: thresholds for paper → live (Plan 7).
    """

    name: ClassVar[str]
    markets: ClassVar[list[str]]
    cadence: ClassVar[Cadence]
    # v1 strategies declare a static list. UniverseFn is reserved for a
    # future plan that adds dynamic universes — and we'll add the union
    # back then; mypy's ClassVar-on-Callable handling is fragile (sees
    # the callable as a method), so we keep the type tight for v1.
    universe: ClassVar[list[str]]
    lookback_bars: ClassVar[int]
    risk: ClassVar[RiskConfig]
    promotion_criteria: ClassVar[PromotionCriteria]
    drift_thresholds: ClassVar[DriftThresholds] = DriftThresholds()

    @abstractmethod
    def generate_signals(
        self,
        asof: date,
        history: pd.DataFrame,
        current_positions: dict[str, Position],
    ) -> list[Signal]:
        """Compute target intent for this tick.

        Args:
            asof: the trading-session date this tick is computed for
                  (already filtered by the scheduler's calendar).
            history: wide DataFrame with rows = `asof` (date), columns =
                     MultiIndex[(ticker, field)] where field ∈
                     {open, high, low, close, volume}. Shape:
                     (lookback_bars, len(universe) * 5).
            current_positions: ticker → current Position for this strategy
                               (paper or live, depending on mode). Empty
                               dict if no positions held.

        Returns: a list of `Signal` (TargetWeight | TargetShares | Exit).
                 Strategies that don't trade on a given asof return [].
        """
        ...
