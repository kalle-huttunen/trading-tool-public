"""Momentum primitives — pure math, no I/O."""

from datetime import date
from typing import Any

import pandas as pd
import pytest

from tradingtool.strategies._lib.momentum import (
    rank_descending,
    total_return_over,
    total_returns_per_ticker,
)


def _build_history(
    closes_per_ticker: dict[str, list[float]],
    start: date = date(2025, 1, 1),
) -> pd.DataFrame:
    """Build a wide MultiIndex DataFrame matching what strategies receive.

    Rows = sequential trading days starting at `start`.
    Columns = MultiIndex[(ticker, field)] where field is 'close' only here.
    """
    n_rows = max(len(v) for v in closes_per_ticker.values())
    index = pd.date_range(start, periods=n_rows, freq="B")  # business days
    frames: dict[tuple[str, str], Any] = {}
    for ticker, closes in closes_per_ticker.items():
        frames[(ticker, "close")] = pd.Series(closes, index=index, dtype=float)
    df = pd.DataFrame(frames)
    df.columns = pd.MultiIndex.from_tuples(list(df.columns), names=["ticker", "field"])
    return df


def test_total_return_over_basic() -> None:
    """A 10% gain over the lookback window → returns 0.10."""
    closes = pd.Series([100.0, 105.0, 110.0])
    assert total_return_over(closes, lookback=2) == pytest.approx(0.10)


def test_total_return_over_negative() -> None:
    """A drawdown produces a negative return."""
    closes = pd.Series([100.0, 90.0, 80.0])
    assert total_return_over(closes, lookback=2) == pytest.approx(-0.20)


def test_total_return_over_zero_lookback_raises() -> None:
    """lookback=0 is meaningless. Catch it loudly."""
    closes = pd.Series([100.0, 105.0])
    with pytest.raises(ValueError, match="lookback"):
        total_return_over(closes, lookback=0)


def test_total_return_over_insufficient_data_raises() -> None:
    """Asking for 100-bar lookback against 10 bars must fail loudly,
    not silently return NaN."""
    closes = pd.Series([100.0] * 10)
    with pytest.raises(ValueError, match="insufficient"):
        total_return_over(closes, lookback=100)


def test_total_returns_per_ticker_uses_close_column() -> None:
    """The dual-momentum logic operates on closes, not open/high/low."""
    history = _build_history({"SPY": [100.0, 110.0, 120.0], "QQQ": [50.0, 52.5, 60.0]})
    result = total_returns_per_ticker(history, ["SPY", "QQQ"], lookback=2)
    assert result["SPY"] == pytest.approx(0.20)
    assert result["QQQ"] == pytest.approx(0.20)


def test_total_returns_per_ticker_missing_ticker_raises() -> None:
    """A typo in the strategy's universe must surface, not produce NaN
    that propagates into the ranking."""
    history = _build_history({"SPY": [100.0, 110.0]})
    with pytest.raises(KeyError, match="QQQ"):
        total_returns_per_ticker(history, ["SPY", "QQQ"], lookback=1)


def test_rank_descending_basic() -> None:
    result = rank_descending({"SPY": 0.05, "QQQ": 0.10, "EFA": 0.02})
    assert result == ["QQQ", "SPY", "EFA"]


def test_rank_descending_stable_on_ties() -> None:
    """When two tickers have identical returns, fall back to alphabetical
    so the strategy's output is deterministic (matters for backtest
    reproducibility)."""
    result = rank_descending({"SPY": 0.05, "QQQ": 0.05, "EFA": 0.10})
    assert result == ["EFA", "QQQ", "SPY"]


def test_rank_descending_handles_nan_by_treating_as_lowest() -> None:
    """A NaN return (insufficient data partway through window) ranks last
    so it's never selected as a winner."""
    result = rank_descending({"SPY": 0.05, "QQQ": float("nan"), "EFA": 0.02})
    assert result[:2] == ["SPY", "EFA"]
    assert result[-1] == "QQQ"
