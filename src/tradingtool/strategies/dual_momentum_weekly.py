"""Dual-momentum weekly reference strategy.

Antonacci-style: each Friday after close, rank the risk-on assets by
6-month total return. If the top risk-on asset beats SHY's 6-month
return, hold the top 2 equally (50/50). Otherwise hold 100% TLT.

This is the v1 occupant of the strategy framework — it exercises every
component (registry, base, _lib/momentum, ABC contract) end-to-end on
day one. The equity-curve regression against Antonacci's published
numbers lives in Plan 4 (requires the backtest engine).
"""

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

# Risk-on set: ranked by 6-month total return to pick the top 2.
RISK_ON_TICKERS: tuple[str, ...] = ("SPY", "QQQ", "EFA", "EEM", "IWM", "GLD")

# Benchmark: SHY (1-3y treasuries). If the top risk-on doesn't beat SHY's
# return, the strategy goes defensive.
BENCHMARK: str = "SHY"

# Fallback: TLT (long bonds). 100% allocation when nothing risk-on beats
# the benchmark.
FALLBACK: str = "TLT"

# 6 months ≈ 126 trading days. Buffer to 132 so a missing bar (e.g., a
# half-day pre-holiday) doesn't trip the insufficient-data check.
_LOOKBACK_DAYS: int = 126


@register_strategy
class DualMomentumWeekly(BaseStrategy):
    name = "dual_momentum_weekly"
    markets = ["US"]
    cadence = Cadence.WEEKLY_FRIDAY_CLOSE
    universe = [*RISK_ON_TICKERS, BENCHMARK, FALLBACK]
    lookback_bars = _LOOKBACK_DAYS + 6  # = 132; small buffer above the 126-day window
    # The strategy intentionally allocates 50% to each of its top 2 picks
    # (or 100% to TLT). Raise the single-name cap to match; the default
    # of 25% would silently reject every order.
    risk = RiskConfig(
        max_position_pct=0.50,
        max_sector_pct=0.50,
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
        # 1. Compute 6-month returns for risk-on + benchmark in one call.
        returns = total_returns_per_ticker(
            history,
            tickers=[*RISK_ON_TICKERS, BENCHMARK],
            lookback=_LOOKBACK_DAYS,
        )
        benchmark_return = returns[BENCHMARK]
        risk_on_returns = {t: returns[t] for t in RISK_ON_TICKERS}

        # 2. Top risk-on must STRICTLY beat the benchmark to enter
        #    (a tie defers to the defensive leg).
        ranked = rank_descending(risk_on_returns)
        top = ranked[0]
        if risk_on_returns[top] > benchmark_return:
            new_targets = set(ranked[:2])
            target_signals: list[Signal] = [TargetWeight(ticker=t, weight=0.5) for t in ranked[:2]]
        else:
            # 3. Defensive: 100% long bonds.
            new_targets = {FALLBACK}
            target_signals = [TargetWeight(ticker=FALLBACK, weight=1.0)]

        # 4. Held tickers that drop out of the new target set must be
        #    exited explicitly — the execution engine does NOT auto-exit
        #    held positions absent from the signal list. Without these,
        #    weekly rebalances accumulate stale legs and blow through the
        #    strategy's gross exposure cap.
        exits: list[Signal] = [Exit(ticker=t) for t in current_positions if t not in new_targets]
        return exits + target_signals
