"""Unit tests for AlpacaNewsClient — mocked httpx, no network."""

from __future__ import annotations

from datetime import UTC, datetime

import httpx
import pytest

from tradingtool.clients._alpaca_http import AlpacaHTTP
from tradingtool.clients.news.alpaca_news import AlpacaNewsClient


def _make_client(transport: httpx.MockTransport) -> AlpacaNewsClient:
    """Build a client with a mocked HTTP layer.

    AlpacaHTTP constructor: AlpacaHTTP(base_url, api_key, api_secret, *,
    settings=None, transport=None). Positional for the first three args,
    keyword-only for the rest.
    """
    http = AlpacaHTTP(
        "https://data.alpaca.markets",
        "test-key",
        "test-secret",
        transport=transport,
    )
    return AlpacaNewsClient(http=http)


_SAMPLE_RESPONSE = {
    "news": [
        {
            "id": 12345,
            "headline": "SPY rallies on Fed news",
            "summary": "S&P 500 ETF closes at all-time high",
            "author": "Reuters",
            "created_at": "2026-05-17T15:00:00Z",
            "updated_at": "2026-05-17T15:01:00Z",
            "url": "https://example.com/news/12345",
            "symbols": ["SPY"],
            "source": "Reuters",
        },
        {
            "id": 12346,
            "headline": "QQQ slips premarket",
            "summary": "Nasdaq futures down on tech rotation",
            "author": "Bloomberg",
            "created_at": "2026-05-17T14:00:00Z",
            "updated_at": "2026-05-17T14:30:00Z",
            "url": "https://example.com/news/12346",
            "symbols": ["QQQ"],
            "source": "Bloomberg",
        },
    ],
    "next_page_token": None,
}


@pytest.mark.asyncio
async def test_fetch_parses_response_shape() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/v1beta1/news"
        return httpx.Response(200, json=_SAMPLE_RESPONSE)

    client = _make_client(httpx.MockTransport(handler))
    events = await client.fetch_since(
        symbols=["SPY", "QQQ"],
        since=datetime(2026, 5, 17, 13, 0, tzinfo=UTC),
    )
    assert len(events) == 2
    spy = events[0]
    assert spy.provider_event_id == "12345"
    assert spy.headline == "SPY rallies on Fed news"
    assert spy.tickers == ["SPY"]
    assert spy.url == "https://example.com/news/12345"
    qqq = events[1]
    assert qqq.provider_event_id == "12346"
    assert qqq.tickers == ["QQQ"]
    await client.close()


@pytest.mark.asyncio
async def test_fetch_handles_empty_results() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"news": [], "next_page_token": None})

    client = _make_client(httpx.MockTransport(handler))
    events = await client.fetch_since(symbols=["NVDA"], since=datetime(2026, 5, 17, tzinfo=UTC))
    assert events == []
    await client.close()


@pytest.mark.asyncio
async def test_fetch_passes_since_as_iso_8601() -> None:
    captured: dict[str, str] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["start"] = request.url.params.get("start") or ""
        captured["symbols"] = request.url.params.get("symbols") or ""
        captured["limit"] = request.url.params.get("limit") or ""
        captured["sort"] = request.url.params.get("sort") or ""
        return httpx.Response(200, json={"news": [], "next_page_token": None})

    client = _make_client(httpx.MockTransport(handler))
    await client.fetch_since(
        symbols=["SPY", "QQQ", "IWM"],
        since=datetime(2026, 5, 17, 13, 0, tzinfo=UTC),
        limit=25,
    )
    assert captured["symbols"] == "SPY,QQQ,IWM"
    assert captured["start"] == "2026-05-17T13:00:00+00:00"
    assert captured["limit"] == "25"
    assert captured["sort"] == "DESC"
    await client.close()


@pytest.mark.asyncio
async def test_fetch_with_empty_symbols_skips_network() -> None:
    raised = {"called": False}

    def handler(request: httpx.Request) -> httpx.Response:
        raised["called"] = True
        return httpx.Response(200, json={"news": []})

    client = _make_client(httpx.MockTransport(handler))
    events = await client.fetch_since(symbols=[], since=datetime(2026, 5, 17, tzinfo=UTC))
    assert events == []
    assert raised["called"] is False  # short-circuit before any HTTP call
    await client.close()
