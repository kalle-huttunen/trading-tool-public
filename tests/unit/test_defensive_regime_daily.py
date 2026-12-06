"""defensive_regime_daily — SPY above its 200-SMA → SPY 100%, else TLT 100%.

Daily-cadence regime filter. Holds equity (SPY) in uptrend, rotates to bonds
(TLT) when the long-term trend breaks. Conservative drawdown sleeve."""

from datetime import date

import numpy as np
import pandas as pd
import pytest

from tradingtool.schemas import TargetWeight
from tradingtool.strategies.defensive_regime_daily import (
    BENCHMARK_TICKER,
    DEFENSIVE_TICKER,
    SMA_WINDOW,
    DefensiveRegimeDaily,
)

# Match the strategy's lookback exactly so fixtures don't accidentally feed
# more or fewer rows than the strategy expects.
N_ROWS = SMA_WINDOW + 10


def _history(spy_closes: np.ndarray, tlt_closes: np.ndarray | None = None) -> pd.DataFrame:
    """Wide MultiIndex DataFrame matching what the scheduler feeds in.

    TLT prices are filler — the strategy reads only SPY for its signal —
    but the column must exist because the universe declares it."""
    if tlt_closes is None:
        tlt_closes = np.full(len(spy_closes), 100.0, dtype=float)
    index = pd.date_range(date(2025, 1, 1), periods=len(spy_closes), freq="B")
    frames = {
        ("SPY", "close"): pd.Series(spy_closes, index=index, dtype=float),
        ("TLT", "close"): pd.Series(tlt_closes, index=index, dtype=float),
    }
    df = pd.DataFrame(frames)
    df.columns = pd.MultiIndex.from_tuples(list(df.columns), names=["ticker", "field"])
    return df


def test_strategy_metadata() -> None:
    """Daily cadence, US market, SPY+TLT universe, 210-bar lookback (200 SMA + buffer)."""
    assert DefensiveRegimeDaily.name == "defensive_regime_daily"
    assert DefensiveRegimeDaily.markets == ["US"]
    assert DefensiveRegimeDaily.cadence.value == "daily_after_close"
    assert set(DefensiveRegimeDaily.universe) == {"SPY", "TLT"}
    assert BENCHMARK_TICKER == "SPY"
    assert DEFENSIVE_TICKER == "TLT"
    assert SMA_WINDOW == 200
    assert DefensiveRegimeDaily.lookback_bars >= SMA_WINDOW
    # The strategy goes 100% into one name — single-name cap must allow that.
    assert DefensiveRegimeDaily.risk.max_position_pct == 1.0


def test_picks_spy_when_close_above_sma() -> None:
    """200 bars at 100, last bar jumps to 110 → SMA ≈ 100, close > SMA → SPY."""
    closes = np.full(N_ROWS, 100.0, dtype=float)
    closes[-1] = 110.0
    s = DefensiveRegimeDaily()
    sigs = s.generate_signals(asof=date(2025, 7, 4), history=_history(closes), current_positions={})
    assert sigs == [TargetWeight(ticker="SPY", weight=1.0)]


def test_picks_tlt_when_close_below_sma() -> None:
    """200 bars at 100, last bar drops to 90 → SMA ≈ 100, close < SMA → TLT."""
    closes = np.full(N_ROWS, 100.0, dtype=float)
    closes[-1] = 90.0
    s = DefensiveRegimeDaily()
    sigs = s.generate_signals(asof=date(2025, 7, 4), history=_history(closes), current_positions={})
    assert sigs == [TargetWeight(ticker="TLT", weight=1.0)]


def test_tie_falls_back_to_defensive() -> None:
    """SPY close == SMA → defensive (TLT). Strict greater-than entry.

    Mirrors dual_momentum_weekly's tie convention: ambiguous regime
    defers to the safer asset rather than entering equity on a flat line."""
    closes = np.full(N_ROWS, 100.0, dtype=float)
    s = DefensiveRegimeDaily()
    sigs = s.generate_signals(asof=date(2025, 7, 4), history=_history(closes), current_positions={})
    assert sigs == [TargetWeight(ticker="TLT", weight=1.0)]


def test_insufficient_history_raises() -> None:
    """Fewer than SMA_WINDOW rows must fail loudly — silently returning []
    would hide a scheduler bug that under-fed the strategy (Rule 12)."""
    short_closes = np.full(10, 100.0, dtype=float)  # << SMA_WINDOW
    s = DefensiveRegimeDaily()
    with pytest.raises(ValueError, match="insufficient"):
        s.generate_signals(
            asof=date(2025, 7, 4),
            history=_history(short_closes),
            current_positions={},
        )


def test_strategy_is_registered_under_its_name() -> None:
    """Auto-discovery picks up the @register_strategy decorator."""
    from tradingtool.strategies import get_strategy

    assert get_strategy("defensive_regime_daily") is DefensiveRegimeDaily
