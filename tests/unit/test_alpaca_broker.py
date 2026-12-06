"""AlpacaBroker tests — exercise each trading endpoint via MockTransport.

The tests cover request *shape* (URL, params, body), response parsing,
and the status mapping (Alpaca's many states → our 7-value enum).
"""

from __future__ import annotations

import json
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Any

import httpx
import pytest

from tradingtool.clients._alpaca_http import AlpacaHTTP
from tradingtool.clients.brokers.alpaca import AlpacaBroker
from tradingtool.clients.brokers.base import (
    BaseBroker,
    BrokerAccount,
    BrokerFill,
    BrokerOrderStatus,
    BrokerPosition,
    HistoricalBar,
)
from tradingtool.clients.exceptions import OrderRejected
from tradingtool.clients.market_data.alpaca_data import AlpacaDataClient
from tradingtool.settings import Settings


def _make_settings(**overrides: Any) -> Settings:
    base: dict[str, Any] = {
        "postgres_user": "u",
        "postgres_password": "p",
        "postgres_db": "db",
        "alpaca_retry_min_wait_seconds": 0.001,
        "alpaca_retry_max_wait_seconds": 0.01,
    }
    base.update(overrides)
    return Settings(**base)


def _make_broker(handler: Any, data_handler: Any | None = None) -> AlpacaBroker:
    settings = _make_settings()
    trading_http = AlpacaHTTP(
        base_url="https://paper-api.alpaca.markets",
        api_key="k",
        api_secret="s",
        settings=settings,
        transport=httpx.MockTransport(handler),
    )
    data_http = AlpacaHTTP(
        base_url="https://data.alpaca.markets",
        api_key="k",
        api_secret="s",
        settings=settings,
        transport=httpx.MockTransport(data_handler if data_handler else handler),
    )
    data_client = AlpacaDataClient(data_http, settings=settings)
    return AlpacaBroker(
        mode="paper",
        trading_http=trading_http,
        data_client=data_client,
        settings=settings,
    )


async def test_satisfies_base_broker_protocol() -> None:
    """Catches accidental signature drift between Protocol and concrete impl."""
    broker = _make_broker(lambda req: httpx.Response(200, json={}))
    try:
        assert isinstance(broker, BaseBroker)
    finally:
        await broker.close()


async def test_submit_market_order_sends_expected_body() -> None:
    seen: dict[str, Any] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal seen
        assert str(request.url).endswith("/v2/orders")
        seen = json.loads(request.content)
        return httpx.Response(200, json={"id": "alpaca-order-1"})

    broker = _make_broker(handler)
    try:
        broker_order_id = await broker.submit_order(
            ticker="SPY",
            side="buy",
            qty=Decimal("10"),
            order_type="market",
            client_order_id="strat-1-asof-20250602-leg-0",
        )
        assert broker_order_id == "alpaca-order-1"
        assert seen == {
            "symbol": "SPY",
            "qty": "10",
            "side": "buy",
            "type": "market",
            "time_in_force": "day",
            "client_order_id": "strat-1-asof-20250602-leg-0",
        }
    finally:
        await broker.close()


async def test_submit_limit_order_includes_limit_price() -> None:
    seen: dict[str, Any] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal seen
        seen = json.loads(request.content)
        return httpx.Response(200, json={"id": "alpaca-order-2"})

    broker = _make_broker(handler)
    try:
        await broker.submit_order(
            ticker="QQQ",
            side="sell",
            qty=Decimal("5"),
            order_type="limit",
            limit_price=Decimal("450.50"),
            time_in_force="gtc",
        )
        assert seen["type"] == "limit"
        assert seen["limit_price"] == "450.50"
        assert seen["time_in_force"] == "gtc"
    finally:
        await broker.close()


async def test_submit_order_400_maps_to_order_rejected() -> None:
    """Alpaca returns 422 (or 400) when buying power is insufficient or the
    symbol is invalid. Surface as OrderRejected (terminal, no retry)."""

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            422,
            json={"code": 40310000, "message": "insufficient buying power"},
        )

    broker = _make_broker(handler)
    try:
        with pytest.raises(OrderRejected):
            await broker.submit_order(
                ticker="SPY", side="buy", qty=Decimal("1000000"), order_type="market"
            )
    finally:
        await broker.close()


async def test_cancel_order_swallows_404() -> None:
    """If the order is already in a terminal state, DELETE /v2/orders/{id}
    can return 404. Treat that as success — the goal (no longer working)
    is achieved."""

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(404, json={"message": "order not found"})

    broker = _make_broker(handler)
    try:
        await broker.cancel_order("alpaca-order-gone")  # must not raise
    finally:
        await broker.close()


async def test_get_order_translates_status() -> None:
    """Alpaca's `accepted` status maps to our `new`; verifies the mapping
    table doesn't silently lose statuses."""

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "id": "alpaca-order-3",
                "status": "accepted",
                "filled_qty": "0",
                "filled_avg_price": None,
                "submitted_at": "2025-06-02T13:30:00Z",
                "filled_at": None,
            },
        )

    broker = _make_broker(handler)
    try:
        status = await broker.get_order("alpaca-order-3")
        assert isinstance(status, BrokerOrderStatus)
        assert status.status == "new"
        assert status.filled_qty == Decimal("0")
        assert status.avg_fill_price is None
        assert status.submitted_at == datetime(2025, 6, 2, 13, 30, tzinfo=UTC)
        assert status.filled_at is None
    finally:
        await broker.close()


async def test_get_fills_since_parses_activities() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert str(request.url).startswith(
            "https://paper-api.alpaca.markets/v2/account/activities/FILL"
        )
        assert request.url.params["after"] == "2025-06-02T13:00:00+00:00"
        return httpx.Response(
            200,
            json=[
                {
                    "id": "fill-1",
                    "order_id": "alpaca-order-1",
                    "symbol": "SPY",
                    "side": "buy",
                    "qty": "10",
                    "price": "500.01",
                    "transaction_time": "2025-06-02T13:30:01Z",
                },
                {
                    "id": "fill-2",
                    "order_id": "alpaca-order-1",
                    "symbol": "SPY",
                    "side": "buy",
                    "qty": "5",
                    "price": "500.05",
                    "transaction_time": "2025-06-02T13:30:02Z",
                },
            ],
        )

    broker = _make_broker(handler)
    try:
        fills = await broker.get_fills_since(datetime(2025, 6, 2, 13, 0, tzinfo=UTC))
        assert len(fills) == 2
        assert isinstance(fills[0], BrokerFill)
        assert fills[0].broker_fill_id == "fill-1"
        assert fills[0].broker_order_id == "alpaca-order-1"
        assert fills[0].ticker == "SPY"
        assert fills[0].side == "buy"
        assert fills[0].qty == Decimal("10")
        assert fills[0].price == Decimal("500.01")
        assert fills[0].currency == "USD"
        assert fills[0].fee == Decimal("0")  # Alpaca = no per-fill commission
    finally:
        await broker.close()


async def test_get_account_returns_decimal_money() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "cash": "10000.00",
                "equity": "12500.50",
                "buying_power": "25000.00",
                "currency": "USD",
            },
        )

    broker = _make_broker(handler)
    try:
        acct = await broker.get_account()
        assert isinstance(acct, BrokerAccount)
        assert acct.equity == Decimal("12500.50")
        assert isinstance(acct.cash, Decimal)
    finally:
        await broker.close()


async def test_list_positions_returns_decimal_qty() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json=[
                {
                    "symbol": "SPY",
                    "qty": "10",
                    "avg_entry_price": "500.00",
                    "market_value": "5030.00",
                },
                {
                    "symbol": "QQQ",
                    "qty": "5",
                    "avg_entry_price": "450.00",
                    "market_value": "2280.00",
                },
            ],
        )

    broker = _make_broker(handler)
    try:
        positions = await broker.list_positions()
        assert len(positions) == 2
        assert all(isinstance(p, BrokerPosition) for p in positions)
        assert positions[0].ticker == "SPY"
        assert positions[0].qty == Decimal("10")
        assert positions[0].market_value == Decimal("5030.00")
    finally:
        await broker.close()


async def test_is_market_open_returns_bool() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "timestamp": "2025-06-02T13:30:00Z",
                "is_open": True,
                "next_open": "2025-06-02T13:30:00Z",
                "next_close": "2025-06-02T20:00:00Z",
            },
        )

    broker = _make_broker(handler)
    try:
        assert await broker.is_market_open() is True
    finally:
        await broker.close()


async def test_historical_bars_delegates_to_data_client() -> None:
    """When `historical_bars` is called on the broker, the call goes to the
    data-API base URL, not the trading-API one."""

    def trading_handler(request: httpx.Request) -> httpx.Response:
        raise AssertionError(
            f"trading handler should not be called for historical_bars; got {request.url}"
        )

    def data_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "bars": {
                    "SPY": [
                        {
                            "t": "2025-06-02T04:00:00Z",
                            "o": 500.0,
                            "h": 505.0,
                            "l": 499.0,
                            "c": 503.0,
                            "v": 1000,
                        }
                    ]
                },
                "next_page_token": None,
            },
        )

    broker = _make_broker(trading_handler, data_handler=data_handler)
    try:
        bars = await broker.historical_bars(["SPY"], date(2025, 6, 2), date(2025, 6, 2))
        assert len(bars) == 1
        assert isinstance(bars[0], HistoricalBar)
        assert bars[0].close == Decimal("503.0")
    finally:
        await broker.close()


async def test_close_disposes_owned_http_clients() -> None:
    """When the broker owns its own AlpacaHTTP (no DI), close() must
    dispose both trading and data clients so CLI scripts don't leak
    connection pools."""
    settings = _make_settings(alpaca_api_key="k", alpaca_api_secret="s")
    broker = AlpacaBroker(mode="paper", settings=settings)
    await broker.close()
    # A second close is idempotent.
    await broker.close()
