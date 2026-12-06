"""Shared HTTP plumbing for both Alpaca clients (trading + market data).

One class so timeouts, auth headers, semaphore-bounded concurrency, and
tenacity retries are tuned in exactly one place. Both `AlpacaBroker`
(brokers/alpaca.py) and `AlpacaDataClient` (market_data/alpaca_data.py)
instantiate one of these — same auth, different base URL.

Module-private (leading underscore): callers should not instantiate
this directly; use the higher-level client classes.
"""

from __future__ import annotations

import asyncio
import logging
from types import TracebackType
from typing import Any

import httpx
from tenacity import (
    AsyncRetrying,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
)

from tradingtool.clients.exceptions import (
    AuthError,
    BrokerError,
    BrokerUnavailable,
    NotFoundError,
    RateLimitError,
)
from tradingtool.settings import Settings, get_settings

logger = logging.getLogger(__name__)


class AlpacaHTTP:
    """Auth + retries + concurrency-bound for one Alpaca host.

    Construction: pass the base URL (paper / live / data) and credentials.
    Tests can inject `transport=httpx.MockTransport(...)` to skip the network.

    Lifetime: own the httpx client. Either call `close()` explicitly or
    use `async with AlpacaHTTP(...) as http:`. Leaking the connection
    pool from a CLI script causes "Event loop is closed" warnings.
    """

    def __init__(
        self,
        base_url: str,
        api_key: str,
        api_secret: str,
        *,
        settings: Settings | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        s = settings or get_settings()
        self._settings = s
        self._client = httpx.AsyncClient(
            base_url=base_url.rstrip("/"),
            headers={
                "APCA-API-KEY-ID": api_key,
                "APCA-API-SECRET-KEY": api_secret,
                "Accept": "application/json",
            },
            timeout=s.alpaca_request_timeout_seconds,
            transport=transport,
        )
        self._sem = asyncio.Semaphore(s.alpaca_max_concurrent_requests)
        self._closed = False

    async def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        await self._client.aclose()

    async def __aenter__(self) -> AlpacaHTTP:
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        await self.close()

    async def get(
        self,
        path: str,
        *,
        params: dict[str, Any] | None = None,
    ) -> Any:
        return await self._request("GET", path, params=params)

    async def post(self, path: str, *, json: dict[str, Any]) -> Any:
        return await self._request("POST", path, json=json)

    async def delete(self, path: str) -> Any:
        return await self._request("DELETE", path)

    async def _request(
        self,
        method: str,
        path: str,
        *,
        params: dict[str, Any] | None = None,
        json: dict[str, Any] | None = None,
    ) -> Any:
        if self._closed:
            raise RuntimeError("AlpacaHTTP is closed; instantiate a fresh client")
        s = self._settings
        async for attempt in AsyncRetrying(
            stop=stop_after_attempt(s.alpaca_max_retries),
            wait=wait_exponential(
                multiplier=s.alpaca_retry_min_wait_seconds,
                max=s.alpaca_retry_max_wait_seconds,
            ),
            retry=retry_if_exception_type((RateLimitError, BrokerUnavailable)),
            reraise=True,
        ):
            with attempt:
                async with self._sem:
                    response = await self._client.request(method, path, params=params, json=json)
                _raise_for_status(response, method=method, path=path)
                if response.status_code == 204 or not response.content:
                    return None
                return response.json()
        # Unreachable: AsyncRetrying with reraise=True either returns
        # successfully or re-raises the last exception.
        raise BrokerError("retry loop exited without result (unreachable)")


def _raise_for_status(response: httpx.Response, *, method: str, path: str) -> None:
    """Map HTTP status → broker exception class. Logged at WARN/ERROR."""
    if response.status_code < 400:
        return
    body_excerpt = response.text[:200]
    msg = f"{response.status_code} {method} {path}: {body_excerpt}"
    if response.status_code in (401, 403):
        logger.error("alpaca_auth_failed status=%s path=%s", response.status_code, path)
        raise AuthError(msg)
    if response.status_code == 429:
        logger.warning("alpaca_rate_limited path=%s", path)
        raise RateLimitError(msg)
    if response.status_code == 404:
        logger.info("alpaca_not_found path=%s", path)
        raise NotFoundError(msg)
    if response.status_code >= 500:
        logger.warning("alpaca_unavailable status=%s path=%s", response.status_code, path)
        raise BrokerUnavailable(msg)
    logger.error("alpaca_client_error status=%s path=%s", response.status_code, path)
    raise BrokerError(msg)
