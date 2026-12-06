"""Defensive regime daily strategy.

A long-term trend filter: 100% SPY when SPY's close is above its 200-day
simple moving average, else 100% TLT. The point is drawdown defense, not
alpha — this is the sleeve that rotates the portfolio out of equity when
the long-term equity trend breaks.

Single-asset position at any time; turnover is low (regime crossovers are
rare). Tie convention matches dual_momentum_weekly: SPY must STRICTLY
exceed its SMA to enter equity; a flat line defers to the defensive leg.
"""

from __future__ import annotations

from datetime import date

import pandas as pd

from tradingtool.schemas import Position, Signal, TargetWeight
from tradingtool.strategies import register_strategy
from tradingtool.strategies.base import (
    BaseStrategy,
    Cadence,
    PromotionCriteria,
    RiskConfig,
)

BENCHMARK_TICKER: str = "SPY"
DEFENSIVE_TICKER: str = "TLT"

SMA_WINDOW: int = 200

# 200-bar SMA needs 200 closes; buffer to 210 so a missing pre-holiday bar
# doesn't trip the insufficient-data check.
_LOOKBACK_BARS: int = SMA_WINDOW + 10


@register_strategy
class DefensiveRegimeDaily(BaseStrategy):
    name = "defensive_regime_daily"
    markets = ["US"]
    cadence = Cadence.DAILY_AFTER_CLOSE
    universe = [BENCHMARK_TICKER, DEFENSIVE_TICKER]
    lookback_bars = _LOOKBACK_BARS
    # Always 100% in a single name → single-name cap must allow that.
    risk = RiskConfig(
        max_position_pct=1.0,
        max_sector_pct=1.0,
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
        spy_closes = history[(BENCHMARK_TICKER, "close")]
        if len(spy_closes) < SMA_WINDOW:
            raise ValueError(
                f"insufficient data: SMA window={SMA_WINDOW} but series has {len(spy_closes)} rows"
            )
        sma = float(spy_closes.iloc[-SMA_WINDOW:].mean())
        last_close = float(spy_closes.iloc[-1])
        if last_close > sma:
            return [TargetWeight(ticker=BENCHMARK_TICKER, weight=1.0)]
        return [TargetWeight(ticker=DEFENSIVE_TICKER, weight=1.0)]
