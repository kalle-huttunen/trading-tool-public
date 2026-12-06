"""MarketDataSource protocol + two implementations.

Protocol-based DI: the engine takes any `MarketDataSource`. Tests inject
InMemoryMarketDataSource (hand-built DataFrames, no DB); production
wires DBMarketDataSource (Task 3, reads market_data_daily).

Conventions matching the strategy-framework contract (Plan 3):
  - `history_window` returns a wide MultiIndex DataFrame; rows = asof
    (DatetimeIndex), columns = (ticker, field) where field ∈
    {open, high, low, close, volume}.
  - All money fields are Decimal in/out (no float arithmetic on prices
    in the engine).
"""

from __future__ import annotations

from datetime import date, datetime, time
from decimal import Decimal
from typing import Protocol, runtime_checkable

import pandas as pd


@runtime_checkable
class MarketDataSource(Protocol):
    """The data interface the backtest engine depends on.

    Methods are async so production can use `await session.execute(...)`
    against Postgres; the in-memory test implementation is async-but-
    non-blocking.
    """

    async def trading_days(
        self,
        market_code: str,
        start: date,
        end: date,
    ) -> list[date]: ...

    async def history_window(
        self,
        asof: date,
        tickers: list[str],
        lookback: int,
    ) -> pd.DataFrame: ...

    async def next_open_prices(
        self,
        asof: date,
        tickers: list[str],
    ) -> dict[str, Decimal] | None: ...


class InMemoryMarketDataSource:
    """A test-only source backed by a single wide MultiIndex DataFrame.

    The fixture holds rows indexed by datetime (one row per session) and
    columns indexed by (ticker, field). One market_code is implicit; if
    a caller asks about a different market, methods return empty results.
    """

    def __init__(self, *, market_code: str, bars: pd.DataFrame) -> None:
        self._market_code = market_code
        self._bars = bars
        # Pre-compute date → row-position map so we can fetch by date without
        # asking pandas to do a typed lookup (mypy doesn't know the index is
        # DatetimeIndex).
        timestamps = pd.to_datetime(bars.index)
        self._asof_to_pos: dict[date, int] = {}
        for pos, ts in enumerate(timestamps):
            self._asof_to_pos.setdefault(ts.date(), pos)
        self._asofs: list[date] = sorted(self._asof_to_pos)

    async def trading_days(self, market_code: str, start: date, end: date) -> list[date]:
        if market_code != self._market_code:
            return []
        return [d for d in self._asofs if start <= d <= end]

    async def history_window(self, asof: date, tickers: list[str], lookback: int) -> pd.DataFrame:
        available = set(self._bars.columns.get_level_values("ticker"))
        missing = [t for t in tickers if t not in available]
        if missing:
            raise KeyError(
                f"tickers not in market data: {missing} (available: {sorted(available)})"
            )
        # Slice rows up to and including `asof`, keep the last `lookback` rows.
        cutoff = datetime.combine(asof, time.max)
        sliced = self._bars[self._bars.index <= cutoff]
        window = sliced.tail(lookback)
        # Keep only the requested tickers.
        cols = [c for c in window.columns if c[0] in tickers]
        return window[cols]

    async def next_open_prices(self, asof: date, tickers: list[str]) -> dict[str, Decimal] | None:
        try:
            i = self._asofs.index(asof)
        except ValueError:
            # `asof` not a trading day in this fixture; pretend no next day.
            return None
        if i + 1 >= len(self._asofs):
            return None
        next_day = self._asofs[i + 1]
        row = self._bars.iloc[self._asof_to_pos[next_day]]
        result: dict[str, Decimal] = {}
        for ticker in tickers:
            try:
                price = row[(ticker, "open")]
            except KeyError as exc:
                raise KeyError(f"ticker {ticker!r} missing 'open' column") from exc
            result[ticker] = Decimal(str(price))
        return result


# ============================================================================
# DB-backed source
# ============================================================================
from sqlalchemy import select  # noqa: E402
from sqlalchemy.ext.asyncio import AsyncSession  # noqa: E402

from tradingtool.models import MarketDataDaily  # noqa: E402


class DBMarketDataSource:
    """Production MarketDataSource backed by `market_data_daily`.

    Stateless apart from the AsyncSession it borrows; the caller owns
    the session's lifetime (open before the backtest, commit/close after).
    """

    def __init__(self, *, session: AsyncSession) -> None:
        self._session = session

    async def trading_days(self, market_code: str, start: date, end: date) -> list[date]:
        stmt = (
            select(MarketDataDaily.asof)
            .where(MarketDataDaily.market_code == market_code)
            .where(MarketDataDaily.asof >= start)
            .where(MarketDataDaily.asof <= end)
            .distinct()
            .order_by(MarketDataDaily.asof)
        )
        result = await self._session.execute(stmt)
        return [row[0] for row in result.all()]

    async def history_window(self, asof: date, tickers: list[str], lookback: int) -> pd.DataFrame:
        stmt = (
            select(
                MarketDataDaily.asof,
                MarketDataDaily.ticker,
                MarketDataDaily.open,
                MarketDataDaily.high,
                MarketDataDaily.low,
                MarketDataDaily.close,
                MarketDataDaily.volume,
            )
            .where(MarketDataDaily.ticker.in_(tickers))
            .where(MarketDataDaily.asof <= asof)
            .order_by(MarketDataDaily.asof.desc())
        )
        result = await self._session.execute(stmt)
        rows = result.all()
        if not rows:
            raise KeyError(f"no bars at or before {asof} for any of {tickers}")
        df_long = pd.DataFrame(
            rows,
            columns=["asof", "ticker", "open", "high", "low", "close", "volume"],
        )
        df_long["asof"] = pd.to_datetime(df_long["asof"])
        # Verify every requested ticker has bars in this window.
        available_tickers = set(df_long["ticker"].unique())
        missing = [t for t in tickers if t not in available_tickers]
        if missing:
            raise KeyError(
                f"tickers not in market data: {missing} "
                f"(available at/before {asof}: {sorted(available_tickers)})"
            )
        # Pivot to wide: rows = asof, cols = MultiIndex[(ticker, field)].
        wide = df_long.pivot(index="asof", columns="ticker")
        # df.pivot returns columns as MultiIndex (field, ticker) by default;
        # swap so it's (ticker, field) to match the strategy contract.
        # (pandas-stubs surfaces the post-pivot columns as Index, but at
        # runtime they're MultiIndex — cast for mypy.)
        new_cols: pd.MultiIndex = wide.columns.swaplevel(0, 1)  # type: ignore[attr-defined]
        new_cols.names = ["ticker", "field"]
        wide.columns = new_cols
        wide = wide.sort_index(axis=1)
        wide = wide.sort_index()
        return wide.tail(lookback)

    async def next_open_prices(self, asof: date, tickers: list[str]) -> dict[str, Decimal] | None:
        next_day_stmt = (
            select(MarketDataDaily.asof)
            .where(MarketDataDaily.ticker.in_(tickers))
            .where(MarketDataDaily.asof > asof)
            .order_by(MarketDataDaily.asof)
            .limit(1)
        )
        next_day_row = (await self._session.execute(next_day_stmt)).first()
        if next_day_row is None:
            return None
        next_day = next_day_row[0]
        opens_stmt = (
            select(MarketDataDaily.ticker, MarketDataDaily.open)
            .where(MarketDataDaily.ticker.in_(tickers))
            .where(MarketDataDaily.asof == next_day)
        )
        rows = (await self._session.execute(opens_stmt)).all()
        return {row[0]: row[1] for row in rows}
