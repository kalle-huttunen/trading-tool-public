"""Alpaca market-data client — daily OHLCV with pagination.

Public surface: `AlpacaDataClient.get_daily_bars(tickers, start, end)`.
Returns a flat list of HistoricalBar regardless of how many tickers or
pages the underlying Alpaca call produced.

Date stamping: Alpaca returns ISO 8601 UTC timestamps. For a daily NYSE
bar dated `2025-01-02T05:00:00Z`, the NYC trading date is 2025-01-02.
We normalize via zoneinfo so `HistoricalBar.asof` is always the NYC
trading date (not the UTC date, which would be off-by-one for late
sessions during winter).

Adjustment policy: `adjustment=raw`. Corporate actions (splits /
dividends) are persisted in `market_data_daily.split_coef` and
`dividend` by a separate ingest (Plan 3+); the bars endpoint here
provides untouched OHLCV.
"""

from __future__ import annotations

import logging
from datetime import date, datetime
from decimal import Decimal
from typing import Any
from zoneinfo import ZoneInfo

from tradingtool.clients._alpaca_http import AlpacaHTTP
from tradingtool.clients.brokers.base import HistoricalBar
from tradingtool.settings import Settings, get_settings

logger = logging.getLogger(__name__)

_NYSE_TZ = ZoneInfo("America/New_York")


class AlpacaDataClient:
    """Daily OHLCV bars from Alpaca's data API v2.

    Lifetime: takes an externally-owned AlpacaHTTP. The owner (typically
    AlpacaBroker, or a CLI script) is responsible for calling `.close()`
    on the http client (or on this data client, which delegates).
    """

    def __init__(
        self,
        http: AlpacaHTTP,
        *,
        settings: Settings | None = None,
    ) -> None:
        self._http = http
        self._settings = settings or get_settings()

    async def close(self) -> None:
        await self._http.close()

    async def get_daily_bars(
        self,
        tickers: list[str],
        start: date,
        end: date,
    ) -> list[HistoricalBar]:
        """Pull all 1Day bars for the given tickers and date range.

        Handles pagination transparently; never returns mid-window.

        Args:
            tickers: list of ticker symbols (e.g. ["SPY", "QQQ"]). Empty
                list → returns [] without hitting the network.
            start: first session date (inclusive).
            end: last session date (inclusive).
        """
        if not tickers:
            return []

        params: dict[str, Any] = {
            "symbols": ",".join(tickers),
            "timeframe": "1Day",
            "start": f"{start.isoformat()}T00:00:00Z",
            "end": f"{end.isoformat()}T23:59:59Z",
            "adjustment": "raw",
            "limit": 10000,
        }

        bars: list[HistoricalBar] = []
        page_token: str | None = None
        while True:
            if page_token is not None:
                params["page_token"] = page_token
            payload = await self._http.get("/v2/stocks/bars", params=params)
            page_bars = payload.get("bars") or {}
            for ticker, ticker_bars in page_bars.items():
                if not ticker_bars:
                    continue
                for raw in ticker_bars:
                    bars.append(_parse_bar(ticker, raw))
            page_token = payload.get("next_page_token")
            if not page_token:
                break

        logger.info(
            "alpaca_bars_fetched tickers=%d start=%s end=%s rows=%d",
            len(tickers),
            start.isoformat(),
            end.isoformat(),
            len(bars),
        )
        return bars


def _parse_bar(ticker: str, raw: dict[str, Any]) -> HistoricalBar:
    """Translate Alpaca's bar shape (`t`, `o`, `h`, `l`, `c`, `v`) into
    our domain `HistoricalBar`. Money fields go through `str()` first
    so Decimal construction is exact (avoids float→Decimal rounding)."""
    return HistoricalBar(
        ticker=ticker,
        asof=_bar_asof(raw["t"]),
        open=Decimal(str(raw["o"])),
        high=Decimal(str(raw["h"])),
        low=Decimal(str(raw["l"])),
        close=Decimal(str(raw["c"])),
        volume=int(raw["v"]),
    )


def _bar_asof(timestamp_iso: str) -> date:
    """Convert Alpaca's UTC bar timestamp to the NYC trading-session date.

    Alpaca emits daily bars stamped with the session's start in UTC. For
    NYSE, that's typically 04:00 UTC (winter, EST) or 04:00–05:00 UTC
    depending on DST. Converting to America/New_York and taking the date
    yields the calendar date of the session, which is what every
    downstream consumer (strategy, backtest, snapshot) expects.
    """
    # fromisoformat in 3.12 understands the trailing "Z" suffix.
    dt = datetime.fromisoformat(timestamp_iso.replace("Z", "+00:00"))
    return dt.astimezone(_NYSE_TZ).date()
