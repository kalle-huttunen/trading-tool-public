"""AlpacaHTTP tests — pure plumbing, no broker logic.

Uses httpx.MockTransport so no network or new dependency.
Verifies: auth headers attach, 401 → AuthError (no retry), 429 →
RateLimitError (retried up to N times), 5xx → BrokerUnavailable
(retried), 2xx → JSON body returned, 204 → None returned.
"""

import asyncio
from typing import Any

import httpx
import pytest

from tradingtool.clients._alpaca_http import AlpacaHTTP
from tradingtool.clients.exceptions import (
    AuthError,
    BrokerError,
    BrokerUnavailable,
    RateLimitError,
)
from tradingtool.settings import Settings


def _make_settings(**overrides: Any) -> Settings:
    """Build a Settings instance bypassing .env so tests are hermetic."""
    base: dict[str, Any] = {
        "postgres_user": "u",
        "postgres_password": "p",
        "postgres_db": "db",
        # Aggressive retry settings keep tests fast — 3 attempts, tiny waits.
        "alpaca_request_timeout_seconds": 5.0,
        "alpaca_max_concurrent_requests": 4,
        "alpaca_max_retries": 3,
        "alpaca_retry_min_wait_seconds": 0.001,
        "alpaca_retry_max_wait_seconds": 0.01,
    }
    base.update(overrides)
    return Settings(**base)


def _http_with_transport(
    transport: httpx.MockTransport,
    settings: Settings | None = None,
) -> AlpacaHTTP:
    return AlpacaHTTP(
        base_url="https://example.com",
        api_key="key",
        api_secret="secret",
        settings=settings or _make_settings(),
        transport=transport,
    )


async def test_get_returns_parsed_json_on_2xx() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.headers["APCA-API-KEY-ID"] == "key"
        assert request.headers["APCA-API-SECRET-KEY"] == "secret"
        return httpx.Response(200, json={"ok": True})

    http = _http_with_transport(httpx.MockTransport(handler))
    try:
        result = await http.get("/v2/account")
        assert result == {"ok": True}
    finally:
        await http.close()


async def test_204_returns_none() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(204)

    http = _http_with_transport(httpx.MockTransport(handler))
    try:
        result = await http.delete("/v2/orders/abc")
        assert result is None
    finally:
        await http.close()


async def test_401_raises_auth_error_without_retry() -> None:
    """401 must surface immediately — retrying burns rate-limit budget on
    a request that will always fail (credentials are wrong)."""
    call_count = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal call_count
        call_count += 1
        return httpx.Response(401, json={"message": "invalid credentials"})

    http = _http_with_transport(httpx.MockTransport(handler))
    try:
        with pytest.raises(AuthError) as excinfo:
            await http.get("/v2/account")
        assert "401" in str(excinfo.value)
        assert call_count == 1, "AuthError must not be retried"
    finally:
        await http.close()


async def test_429_is_retried_then_succeeds() -> None:
    """Rate limits are normal under bursty data ingest. Two 429s then a
    success should yield a successful result on the third attempt."""
    responses = [
        httpx.Response(429, json={"message": "too many requests"}),
        httpx.Response(429, json={"message": "too many requests"}),
        httpx.Response(200, json={"bars": []}),
    ]
    call_count = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal call_count
        call_count += 1
        return responses[call_count - 1]

    http = _http_with_transport(httpx.MockTransport(handler))
    try:
        result = await http.get("/v2/stocks/bars")
        assert result == {"bars": []}
        assert call_count == 3
    finally:
        await http.close()


async def test_429_exhausts_retries_then_raises_rate_limit() -> None:
    """If retries are exhausted, surface RateLimitError so the caller can
    decide (alert, requeue, fail the job)."""
    call_count = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal call_count
        call_count += 1
        return httpx.Response(429, json={"message": "too many requests"})

    http = _http_with_transport(httpx.MockTransport(handler))
    try:
        with pytest.raises(RateLimitError):
            await http.get("/v2/stocks/bars")
        assert call_count == 3, "should attempt up to alpaca_max_retries times"
    finally:
        await http.close()


async def test_500_is_retried_as_broker_unavailable() -> None:
    responses = [
        httpx.Response(503, text="upstream timeout"),
        httpx.Response(200, json={"ok": True}),
    ]
    call_count = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal call_count
        call_count += 1
        return responses[call_count - 1]

    http = _http_with_transport(httpx.MockTransport(handler))
    try:
        result = await http.get("/v2/account")
        assert result == {"ok": True}
        assert call_count == 2
    finally:
        await http.close()


async def test_4xx_other_than_429_401_raises_broker_error() -> None:
    """A 400 (bad symbol, malformed payload) is terminal but is neither
    Auth nor RateLimit — must surface as plain BrokerError."""

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(400, json={"message": "symbol not recognised"})

    http = _http_with_transport(httpx.MockTransport(handler))
    try:
        with pytest.raises(BrokerError) as excinfo:
            await http.get("/v2/stocks/bars")
        # Must not be one of the retriable / auth subclasses
        assert not isinstance(excinfo.value, (AuthError, RateLimitError, BrokerUnavailable))
    finally:
        await http.close()


async def test_post_sends_json_body() -> None:
    """POST /v2/orders requires a JSON body — this is what `submit_order` uses."""
    seen_body: dict[str, Any] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal seen_body
        import json

        seen_body = json.loads(request.content)
        return httpx.Response(200, json={"id": "abc-123"})

    http = _http_with_transport(httpx.MockTransport(handler))
    try:
        await http.post("/v2/orders", json={"symbol": "SPY", "qty": "10"})
        assert seen_body == {"symbol": "SPY", "qty": "10"}
    finally:
        await http.close()


async def test_async_context_manager_closes() -> None:
    """async with usage closes the underlying httpx client on exit."""

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={})

    async with _http_with_transport(httpx.MockTransport(handler)) as http:
        await http.get("/v2/account")
    # After exit, the client must be closed; further calls should fail.
    with pytest.raises(RuntimeError):
        await http.get("/v2/account")


async def test_concurrent_calls_are_bounded_by_semaphore() -> None:
    """The semaphore prevents bursting past max_concurrent_requests, which
    is what keeps us under Alpaca's rate budget during bursty ingest."""
    in_flight = 0
    peak = 0
    lock = asyncio.Lock()

    async def slow_handler(request: httpx.Request) -> httpx.Response:
        nonlocal in_flight, peak
        async with lock:
            in_flight += 1
            peak = max(peak, in_flight)
        await asyncio.sleep(0.02)
        async with lock:
            in_flight -= 1
        return httpx.Response(200, json={})

    transport = httpx.MockTransport(slow_handler)
    http = AlpacaHTTP(
        base_url="https://example.com",
        api_key="k",
        api_secret="s",
        settings=_make_settings(alpaca_max_concurrent_requests=2),
        transport=transport,
    )
    try:
        await asyncio.gather(*[http.get(f"/v2/x/{i}") for i in range(6)])
        assert peak <= 2, f"in-flight peak {peak} exceeds semaphore size 2"
    finally:
        await http.close()
