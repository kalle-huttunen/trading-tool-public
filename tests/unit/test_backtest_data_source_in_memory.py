"""InMemoryMarketDataSource — tests that exercise the protocol shape
on a hand-built fixture so later tests can rely on the same shape."""

from datetime import date
from decimal import Decimal
from typing import Any

import pandas as pd
import pytest

from tradingtool.services.backtest.data_source import (
    InMemoryMarketDataSource,
    MarketDataSource,
)


def _build_bars(
    closes_per_ticker: dict[str, list[float]],
    opens_per_ticker: dict[str, list[float]] | None = None,
    start: date = date(2025, 1, 6),  # a Monday so we get clean B-day index
) -> pd.DataFrame:
    """Build a wide DataFrame; columns = MultiIndex[(ticker, field)]."""
    n = max(len(v) for v in closes_per_ticker.values())
    index = pd.date_range(start, periods=n, freq="B")
    frames: dict[tuple[str, str], Any] = {}
    for ticker, closes in closes_per_ticker.items():
        frames[(ticker, "close")] = pd.Series(closes, index=index, dtype=float)
        opens = (opens_per_ticker or {}).get(ticker)
        if opens is None:
            opens = closes  # default: open == previous-day close (good enough for tests)
        frames[(ticker, "open")] = pd.Series(opens, index=index, dtype=float)
    df = pd.DataFrame(frames)
    df.columns = pd.MultiIndex.from_tuples(list(df.columns), names=["ticker", "field"])
    return df


async def test_in_memory_source_satisfies_protocol() -> None:
    """isinstance check against the runtime_checkable protocol."""
    src = InMemoryMarketDataSource(market_code="US", bars=_build_bars({"SPY": [100.0]}))
    assert isinstance(src, MarketDataSource)


async def test_trading_days_returns_index_dates_in_range() -> None:
    """trading_days uses whatever asofs are present in the input bars
    — no calendar magic; the engine trusts ingest to be calendar-correct."""
    src = InMemoryMarketDataSource(
        market_code="US",
        bars=_build_bars({"SPY": [100.0, 101.0, 102.0, 103.0, 104.0]}),
    )
    days = await src.trading_days(
        market_code="US",
        start=date(2025, 1, 7),  # exclude the first day in the fixture
        end=date(2025, 1, 9),  # exclude the last
    )
    # The fixture starts on Mon 2025-01-06 with 5 business days.
    # Days = Tue/Wed/Thu = 2025-01-07, 08, 09
    assert days == [date(2025, 1, 7), date(2025, 1, 8), date(2025, 1, 9)]


async def test_trading_days_unknown_market_returns_empty() -> None:
    """A market the source doesn't know about → empty list. The engine
    raises higher up; the source itself is a dumb pipe."""
    src = InMemoryMarketDataSource(market_code="US", bars=_build_bars({"SPY": [100.0, 101.0]}))
    days = await src.trading_days(
        market_code="EU-DE", start=date(2025, 1, 6), end=date(2025, 1, 10)
    )
    assert days == []


async def test_history_window_returns_lookback_rows_per_ticker() -> None:
    """The slice ends inclusively at asof; the strategy gets exactly
    lookback rows (or fewer at the start of available data)."""
    src = InMemoryMarketDataSource(
        market_code="US",
        bars=_build_bars(
            {"SPY": [100.0, 101.0, 102.0, 103.0, 104.0]},
            start=date(2025, 1, 6),
        ),
    )
    # asof = 2025-01-09 (Thu), lookback = 3 → rows for Tue/Wed/Thu.
    window = await src.history_window(
        asof=date(2025, 1, 9),
        tickers=["SPY"],
        lookback=3,
    )
    assert len(window) == 3
    assert window.index[-1].date() == date(2025, 1, 9)
    assert window[("SPY", "close")].tolist() == [101.0, 102.0, 103.0]


async def test_history_window_raises_on_unknown_ticker() -> None:
    src = InMemoryMarketDataSource(
        market_code="US",
        bars=_build_bars({"SPY": [100.0, 101.0]}),
    )
    with pytest.raises(KeyError, match="QQQ"):
        await src.history_window(asof=date(2025, 1, 7), tickers=["SPY", "QQQ"], lookback=2)


async def test_next_open_prices_returns_open_of_next_day() -> None:
    """Spec section 11.3 — orders fill at next-day open."""
    src = InMemoryMarketDataSource(
        market_code="US",
        bars=_build_bars(
            closes_per_ticker={"SPY": [100.0, 101.0, 102.0]},
            opens_per_ticker={"SPY": [99.5, 100.7, 101.5]},
            start=date(2025, 1, 6),
        ),
    )
    # asof = 2025-01-06 (Mon); next trading day is Tue 2025-01-07 with open 100.7
    nxt = await src.next_open_prices(asof=date(2025, 1, 6), tickers=["SPY"])
    assert nxt is not None
    assert nxt["SPY"] == Decimal("100.7")


async def test_next_open_prices_returns_none_at_end_of_window() -> None:
    src = InMemoryMarketDataSource(
        market_code="US",
        bars=_build_bars({"SPY": [100.0, 101.0]}, start=date(2025, 1, 6)),
    )
    # asof = the very last bar → no next day
    nxt = await src.next_open_prices(asof=date(2025, 1, 7), tickers=["SPY"])
    assert nxt is None
