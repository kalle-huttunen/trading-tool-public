"""AlpacaDataClient — pagination, ticker fan-out, bar parsing.

MockTransport returns canned Alpaca-shaped responses; the test verifies
that:
  - per-ticker bars are concatenated into a flat list
  - timestamps are normalized to NYC trading dates
  - pagination is followed until next_page_token is None
  - empty result for a ticker doesn't crash the loop
"""

from datetime import date
from decimal import Decimal
from typing import Any

import httpx

from tradingtool.clients._alpaca_http import AlpacaHTTP
from tradingtool.clients.market_data.alpaca_data import AlpacaDataClient
from tradingtool.settings import Settings


def _make_settings() -> Settings:
    return Settings(
        postgres_user="u",
        postgres_password="p",
        postgres_db="db",
        alpaca_retry_min_wait_seconds=0.001,
        alpaca_retry_max_wait_seconds=0.01,
    )


def _make_data_client(handler: Any) -> AlpacaDataClient:
    settings = _make_settings()
    http = AlpacaHTTP(
        base_url="https://data.alpaca.markets",
        api_key="k",
        api_secret="s",
        settings=settings,
        transport=httpx.MockTransport(handler),
    )
    return AlpacaDataClient(http, settings=settings)


def _bar(t: str, **overrides: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "t": t,
        "o": 100.0,
        "h": 101.0,
        "l": 99.5,
        "c": 100.5,
        "v": 1_000_000,
    }
    base.update(overrides)
    return base


async def test_single_ticker_single_page_returns_normalized_bars() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.params["symbols"] == "SPY"
        assert request.url.params["timeframe"] == "1Day"
        assert request.url.params["adjustment"] == "raw"
        return httpx.Response(
            200,
            json={
                "bars": {
                    "SPY": [
                        _bar("2025-06-02T04:00:00Z", o=500.0, h=505.0, l=499.0, c=503.0, v=10),
                        _bar("2025-06-03T04:00:00Z", o=503.0, h=507.0, l=502.0, c=506.0, v=12),
                    ],
                },
                "next_page_token": None,
            },
        )

    client = _make_data_client(handler)
    try:
        bars = await client.get_daily_bars(["SPY"], date(2025, 6, 2), date(2025, 6, 3))
        assert len(bars) == 2
        assert bars[0].ticker == "SPY"
        assert bars[0].asof == date(2025, 6, 2)  # NYC date for 04:00 UTC bar
        assert bars[0].open == Decimal("500.0")
        assert bars[0].close == Decimal("503.0")
        assert bars[0].volume == 10
        assert bars[1].asof == date(2025, 6, 3)
    finally:
        await client.close()


async def test_multi_ticker_response_is_flattened() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "bars": {
                    "SPY": [_bar("2025-06-02T04:00:00Z", c=503.0)],
                    "QQQ": [_bar("2025-06-02T04:00:00Z", c=450.0)],
                },
                "next_page_token": None,
            },
        )

    client = _make_data_client(handler)
    try:
        bars = await client.get_daily_bars(["SPY", "QQQ"], date(2025, 6, 2), date(2025, 6, 2))
        by_ticker = {b.ticker: b for b in bars}
        assert set(by_ticker) == {"SPY", "QQQ"}
        assert by_ticker["SPY"].close == Decimal("503.0")
        assert by_ticker["QQQ"].close == Decimal("450.0")
    finally:
        await client.close()


async def test_pagination_follows_next_page_token() -> None:
    """When next_page_token is non-null, refetch with &page_token=... until exhausted.
    Verifies the loop terminates and that bars from all pages are returned."""
    pages = [
        {
            "bars": {"SPY": [_bar("2025-06-02T04:00:00Z", c=500.0)]},
            "next_page_token": "tok-2",
        },
        {
            "bars": {"SPY": [_bar("2025-06-03T04:00:00Z", c=503.0)]},
            "next_page_token": None,
        },
    ]
    call_count = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal call_count
        if call_count == 0:
            assert "page_token" not in request.url.params
        else:
            assert request.url.params["page_token"] == "tok-2"
        body = pages[call_count]
        call_count += 1
        return httpx.Response(200, json=body)

    client = _make_data_client(handler)
    try:
        bars = await client.get_daily_bars(["SPY"], date(2025, 6, 2), date(2025, 6, 3))
        assert len(bars) == 2
        assert call_count == 2
    finally:
        await client.close()


async def test_empty_response_yields_empty_list() -> None:
    """A delisted symbol or a pre-IPO date range returns {"bars": {}, "next_page_token": null}
    — must not crash, must return an empty list."""

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"bars": {}, "next_page_token": None})

    client = _make_data_client(handler)
    try:
        bars = await client.get_daily_bars(["DELISTED"], date(2025, 6, 2), date(2025, 6, 2))
        assert bars == []
    finally:
        await client.close()


async def test_ticker_with_no_bars_is_silently_skipped() -> None:
    """Some tickers in a multi-ticker request may have no bars in the
    window. The response key for that ticker may be missing entirely
    or be an empty list. Neither should crash the iterator."""

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "bars": {
                    "SPY": [_bar("2025-06-02T04:00:00Z", c=500.0)],
                    "QQQ": [],
                },
                "next_page_token": None,
            },
        )

    client = _make_data_client(handler)
    try:
        bars = await client.get_daily_bars(
            ["SPY", "QQQ", "EFA"], date(2025, 6, 2), date(2025, 6, 2)
        )
        assert {b.ticker for b in bars} == {"SPY"}
    finally:
        await client.close()


async def test_empty_ticker_list_is_a_no_op() -> None:
    """Defensive: calling get_daily_bars([]) must not hit the network."""
    hit = False

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal hit
        hit = True
        return httpx.Response(200, json={})

    client = _make_data_client(handler)
    try:
        bars = await client.get_daily_bars([], date(2025, 6, 2), date(2025, 6, 2))
        assert bars == []
        assert hit is False
    finally:
        await client.close()
