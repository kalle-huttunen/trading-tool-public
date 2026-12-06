"""Sector rotation: monthly top-3 of the 11 SPDR sector ETFs by 3-month return.

Intra-equity rotation sleeve — orthogonal in signal source (sector-level
trend) to dual_momentum_weekly (asset-class trend) even though both are
trend-following families. Held sectors that drop out of the new top-3 are
exited explicitly, because the execution engine does NOT auto-exit
held-but-not-targeted tickers (see
`execution_engine.py::_targets_to_proposed_orders`)."""

from __future__ import annotations

from datetime import date

import pandas as pd

from tradingtool.schemas import Exit, Position, Signal, TargetWeight
from tradingtool.strategies import register_strategy
from tradingtool.strategies._lib.momentum import (
    rank_descending,
    total_returns_per_ticker,
)
from tradingtool.strategies.base import (
    BaseStrategy,
    Cadence,
    PromotionCriteria,
    RiskConfig,
)

# The 11 SPDR sector ETFs covering the GICS sector taxonomy.
SECTORS: tuple[str, ...] = (
    "XLK",  # Technology
    "XLF",  # Financials
    "XLE",  # Energy
    "XLV",  # Health Care
    "XLP",  # Consumer Staples
    "XLY",  # Consumer Discretionary
    "XLI",  # Industrials
    "XLB",  # Materials
    "XLU",  # Utilities
    "XLRE",  # Real Estate
    "XLC",  # Communication Services
)

TOP_N: int = 3

# 3 months ≈ 63 trading days. Strategy lookback adds a small buffer so a
# missing pre-holiday bar doesn't trip the insufficient-data check.
LOOKBACK_DAYS: int = 63
_LOOKBACK_BARS: int = LOOKBACK_DAYS + 7


@register_strategy
class SectorRotationMonthly(BaseStrategy):
    name = "sector_rotation_monthly"
    markets = ["US"]
    cadence = Cadence.MONTHLY_FIRST_BDAY
    universe = list(SECTORS)
    lookback_bars = _LOOKBACK_BARS
    # Target is 1/3 per position; cap at 0.40 to allow modest drift between
    # monthly rebalances without rejecting the next buy.
    risk = RiskConfig(
        max_position_pct=0.40,
        max_sector_pct=0.40,
        max_gross_exposure=1.0,
        max_daily_loss_pct=0.03,
    )
    promotion_criteria = PromotionCriteria()

    def generate_signals(
        self,
        asof: date,
        history: pd.DataFrame,
        current_positions: dict[str, Position],
    ) -> list[Signal]:
        returns = total_returns_per_ticker(
            history,
            tickers=list(SECTORS),
            lookback=LOOKBACK_DAYS,
        )
        ranked = rank_descending(returns)
        top = set(ranked[:TOP_N])

        signals: list[Signal] = []
        # Explicit Exit for any held sector that fell out of the new top-N.
        for held_ticker in current_positions:
            if held_ticker not in top:
                signals.append(Exit(ticker=held_ticker))

        weight = 1.0 / TOP_N
        for ticker in ranked[:TOP_N]:
            signals.append(TargetWeight(ticker=ticker, weight=weight))
        return signals
