"""Connors RSI-2 mean-reversion on SPY with a 200-SMA trend filter.

Contrarian short-window sleeve. The trend filter is essential — Connors'
RSI(2) signals taken below the 200-day SMA historically chase drawdowns
rather than mean-revert, so we only buy oversold dips inside an uptrend.

Single-asset (SPY) for v1: keeps capital sizing clean at €2k allocations
where a 1/3-weight on a $700 SPY would round down to 0 shares anyway."""

from __future__ import annotations

from datetime import date

import numpy as np
import pandas as pd

from tradingtool.schemas import Exit, Position, Signal, TargetWeight
from tradingtool.strategies import register_strategy
from tradingtool.strategies.base import (
    BaseStrategy,
    Cadence,
    PromotionCriteria,
    RiskConfig,
)

TICKER: str = "SPY"

RSI_PERIOD: int = 2
SMA_WINDOW: int = 200

# Connors' canonical thresholds.
OVERSOLD: float = 10.0
OVERBOUGHT: float = 70.0

_LOOKBACK_BARS: int = SMA_WINDOW + 10  # SMA window + RSI(2) needs 3 closes; 10 is plenty


def _rsi(closes: pd.Series, period: int) -> float:
    """Simple-average RSI over `period` bars, evaluated at the last close.

    Uses the SMA-of-gains/losses formulation (the version Connors' RSI-2
    rules are written against). Returns 100 when there are zero losses,
    matching the standard convention for an entirely-up window.

    The DB-backed market_data source feeds closes as `Decimal`; coerce to
    float64 up front so numpy reductions don't choke on Decimal + float
    mixing inside np.where."""
    closes_f = np.asarray(closes, dtype=float)
    delta = np.diff(closes_f)
    if len(delta) < period:
        raise ValueError(
            f"insufficient data: RSI period={period} but only {len(delta)} diffs available"
        )
    window = delta[-period:]
    avg_gain = float(np.where(window > 0, window, 0.0).mean())
    avg_loss = float(np.where(window < 0, -window, 0.0).mean())
    if avg_loss == 0.0:
        return 100.0
    rs = avg_gain / avg_loss
    return 100.0 - 100.0 / (1.0 + rs)


@register_strategy
class Rsi2MeanReversionDaily(BaseStrategy):
    name = "rsi2_mean_reversion_daily"
    markets = ["US"]
    cadence = Cadence.DAILY_AFTER_CLOSE
    universe = [TICKER]
    lookback_bars = _LOOKBACK_BARS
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
        closes = history[(TICKER, "close")]
        if len(closes) < SMA_WINDOW:
            raise ValueError(
                f"insufficient data: SMA window={SMA_WINDOW} but series has {len(closes)} rows"
            )
        sma = float(closes.iloc[-SMA_WINDOW:].mean())
        last_close = float(closes.iloc[-1])
        rsi = _rsi(closes, RSI_PERIOD)
        holding = TICKER in current_positions

        if holding and rsi > OVERBOUGHT:
            return [Exit(ticker=TICKER)]
        if not holding and rsi < OVERSOLD and last_close > sma:
            return [TargetWeight(ticker=TICKER, weight=1.0)]
        return []
