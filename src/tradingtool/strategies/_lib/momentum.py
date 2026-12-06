"""Momentum primitives.

Pure functions of pandas data. No I/O, no strategy state. Reusable by
any strategy that ranks tickers by realized return over a lookback window.

Conventions:
  - `closes` is a 1-D pd.Series of prices indexed by date.
  - `history` is a wide MultiIndex DataFrame (rows=asof, columns=(ticker, field)).
  - All functions raise ValueError / KeyError on bad input rather than
    returning NaN; silent NaN propagation has historically hidden bugs
    (a stale ticker silently "wins" the ranking).
"""

from __future__ import annotations

import math

import pandas as pd


def total_return_over(closes: pd.Series, lookback: int) -> float:
    """Total return between `closes.iloc[-1]` and `closes.iloc[-1 - lookback]`.

    Args:
        closes: price series (newest at the bottom).
        lookback: number of bars in the window. Must be >= 1.

    Returns: (P_t / P_{t-lookback}) - 1 as a float.

    Raises:
        ValueError: lookback < 1 or len(closes) <= lookback.
    """
    if lookback < 1:
        raise ValueError(f"lookback must be >= 1, got {lookback}")
    if len(closes) <= lookback:
        raise ValueError(
            f"insufficient data: lookback={lookback} but series has {len(closes)} rows"
        )
    p_now = float(closes.iloc[-1])
    p_then = float(closes.iloc[-1 - lookback])
    return (p_now / p_then) - 1.0


def total_returns_per_ticker(
    history: pd.DataFrame,
    tickers: list[str],
    lookback: int,
) -> dict[str, float]:
    """Map each ticker to its `total_return_over` on close.

    Args:
        history: wide MultiIndex DataFrame; columns include
                 (ticker, "close") for each ticker in `tickers`.
        tickers: which tickers to compute for.
        lookback: passed through to total_return_over.

    Raises:
        KeyError: any requested ticker is missing from `history`.
    """
    result: dict[str, float] = {}
    available_tickers = sorted(set(history.columns.get_level_values("ticker")))
    for ticker in tickers:
        if ticker not in available_tickers:
            raise KeyError(f"ticker {ticker!r} not in history (available: {available_tickers})")
        closes = history[(ticker, "close")]
        result[ticker] = total_return_over(closes, lookback)
    return result


def rank_descending(returns: dict[str, float]) -> list[str]:
    """Return tickers sorted by return, highest first.

    Ties broken alphabetically (ascending) so output is deterministic
    across runs. NaN returns rank last (treated as -inf) so a
    data-quality bug never produces a NaN winner.
    """

    def sort_key(item: tuple[str, float]) -> tuple[float, str]:
        ticker, ret = item
        # Negate the return so larger values sort first; tickers sort
        # ascending (alphabetical tie-break).
        sortable = -ret if not math.isnan(ret) else math.inf
        return (sortable, ticker)

    return [t for t, _ in sorted(returns.items(), key=sort_key)]
