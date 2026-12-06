"""Alpaca broker implementation.

Surface: trading API v2 (orders / account / positions / clock / activities)
plus a delegated data path for historical bars. One AlpacaBroker instance
binds to one mode ("paper" or "live") via the trading base URL; the data
path is mode-independent (same data.alpaca.markets host either way).

Composition:
  - `trading_http`: AlpacaHTTP bound to the paper/live base URL
  - `data_client`: AlpacaDataClient wrapping a separate AlpacaHTTP
                   bound to the data base URL

Both are owned by the broker unless injected (testing seam). `close()`
disposes only the http clients this broker actually owns, so an injected
test-owned client doesn't get double-closed.
"""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from types import TracebackType
from typing import Any, Literal

from tradingtool.clients._alpaca_http import AlpacaHTTP
from tradingtool.clients.brokers.base import (
    BrokerAccount,
    BrokerAsset,
    BrokerFill,
    BrokerMode,
    BrokerOrderState,
    BrokerOrderStatus,
    BrokerPosition,
    HistoricalBar,
    OrderSide,
    OrderTypeLiteral,
    TimeInForce,
)
from tradingtool.clients.exceptions import (
    AuthError,
    BrokerError,
    BrokerUnavailable,
    NotFoundError,
    OrderRejected,
    RateLimitError,
)
from tradingtool.clients.market_data.alpaca_data import AlpacaDataClient
from tradingtool.settings import Settings, get_settings

# Map Alpaca's documented order statuses to our 7-value enum.
# (Reference: https://docs.alpaca.markets/docs/orders-at-alpaca#order-lifecycle)
_ALPACA_STATUS_MAP: dict[str, BrokerOrderState] = {
    "new": "new",
    "accepted": "new",
    "pending_new": "new",
    "accepted_for_bidding": "new",
    "partially_filled": "partially_filled",
    "filled": "filled",
    "done_for_day": "canceled",
    "canceled": "canceled",
    "pending_cancel": "pending_cancel",
    "expired": "expired",
    "rejected": "rejected",
    "replaced": "rejected",
    "pending_replace": "rejected",
    "suspended": "rejected",
}


class AlpacaBroker:
    """Concrete BaseBroker implementation backed by Alpaca's v2 APIs."""

    name: str = "alpaca"

    def __init__(
        self,
        mode: BrokerMode,
        *,
        trading_http: AlpacaHTTP | None = None,
        data_client: AlpacaDataClient | None = None,
        settings: Settings | None = None,
    ) -> None:
        s = settings or get_settings()
        self.mode: BrokerMode = mode
        self._owned: list[AlpacaHTTP | AlpacaDataClient] = []

        if trading_http is None:
            base_url = s.alpaca_base_url_paper if mode == "paper" else s.alpaca_base_url_live
            trading_http = AlpacaHTTP(
                base_url=base_url,
                api_key=s.alpaca_api_key,
                api_secret=s.alpaca_api_secret,
                settings=s,
            )
            self._owned.append(trading_http)
        self._trading = trading_http

        if data_client is None:
            data_http = AlpacaHTTP(
                base_url=s.alpaca_data_base_url,
                api_key=s.alpaca_api_key,
                api_secret=s.alpaca_api_secret,
                settings=s,
            )
            self._owned.append(data_http)
            data_client = AlpacaDataClient(data_http, settings=s)
        self._data = data_client

    async def close(self) -> None:
        for owned in self._owned:
            await owned.close()
        self._owned.clear()

    async def __aenter__(self) -> AlpacaBroker:
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        await self.close()

    # ----- data side -----

    async def historical_bars(
        self,
        tickers: list[str],
        start: date,
        end: date,
    ) -> list[HistoricalBar]:
        return await self._data.get_daily_bars(tickers, start, end)

    # ----- trading side -----

    async def submit_order(
        self,
        ticker: str,
        side: OrderSide,
        qty: Decimal,
        order_type: OrderTypeLiteral,
        limit_price: Decimal | None = None,
        time_in_force: TimeInForce = "day",
        client_order_id: str | None = None,
    ) -> str:
        body: dict[str, Any] = {
            "symbol": ticker,
            "qty": _decimal_str(qty),
            "side": side,
            "type": order_type,
            "time_in_force": time_in_force,
        }
        if order_type == "limit":
            if limit_price is None:
                raise ValueError("limit_price required for limit orders")
            body["limit_price"] = _decimal_str(limit_price)
        if client_order_id is not None:
            body["client_order_id"] = client_order_id

        try:
            payload = await self._trading.post("/v2/orders", json=body)
        except BrokerError as exc:
            # Translate any non-retriable client-side error into OrderRejected
            # so the execution engine has a stable handle. Auth + transient
            # classes pass through unchanged.
            if isinstance(exc, AuthError | RateLimitError | BrokerUnavailable):
                raise
            raise OrderRejected(str(exc)) from exc
        broker_order_id = payload["id"]
        if not isinstance(broker_order_id, str):
            raise BrokerError(f"unexpected order id type: {type(broker_order_id)!r}")
        return broker_order_id

    async def cancel_order(self, broker_order_id: str) -> None:
        try:
            await self._trading.delete(f"/v2/orders/{broker_order_id}")
        except NotFoundError:
            # 404 from DELETE means "already in a terminal state" — the
            # intent (no longer working) is satisfied.
            return

    async def get_order(self, broker_order_id: str) -> BrokerOrderStatus:
        payload = await self._trading.get(f"/v2/orders/{broker_order_id}")
        return _parse_order_status(payload)

    async def get_fills_since(self, since: datetime) -> list[BrokerFill]:
        payload = await self._trading.get(
            "/v2/account/activities/FILL",
            params={"after": since.isoformat()},
        )
        if not isinstance(payload, list):
            raise BrokerError(f"expected list from activities endpoint, got {type(payload)!r}")
        return [_parse_fill(row) for row in payload]

    async def get_account(self) -> BrokerAccount:
        payload = await self._trading.get("/v2/account")
        return BrokerAccount(
            cash=Decimal(str(payload["cash"])),
            equity=Decimal(str(payload["equity"])),
            buying_power=Decimal(str(payload["buying_power"])),
            currency=payload.get("currency", "USD"),
        )

    async def list_positions(self) -> list[BrokerPosition]:
        payload = await self._trading.get("/v2/positions")
        if not isinstance(payload, list):
            raise BrokerError(f"expected list from positions endpoint, got {type(payload)!r}")
        return [_parse_position(row) for row in payload]

    async def is_market_open(self) -> bool:
        payload = await self._trading.get("/v2/clock")
        return bool(payload.get("is_open", False))

    async def get_asset(self, symbol: str) -> BrokerAsset | None:
        """Look up a single asset by symbol via Alpaca's /v2/assets endpoint.

        Returns None on 404 (`NotFoundError`). Propagates other broker
        errors so the service layer can surface them as 502.
        """
        try:
            payload = await self._trading.get(f"/v2/assets/{symbol.upper()}")
        except NotFoundError:
            return None
        return BrokerAsset(
            symbol=payload["symbol"],
            asset_class=payload["class"],
            exchange=payload["exchange"],
            status=payload["status"],
            tradable=bool(payload["tradable"]),
        )


def _decimal_str(value: Decimal) -> str:
    """Render Decimal without scientific notation. Alpaca rejects '1E+1'."""
    return format(value, "f")


def _parse_order_status(payload: dict[str, Any]) -> BrokerOrderStatus:
    raw_status = payload.get("status")
    if not isinstance(raw_status, str) or raw_status not in _ALPACA_STATUS_MAP:
        raise BrokerError(f"unknown alpaca order status: {raw_status!r}")
    avg_price_raw = payload.get("filled_avg_price")
    return BrokerOrderStatus(
        broker_order_id=str(payload["id"]),
        status=_ALPACA_STATUS_MAP[raw_status],
        filled_qty=Decimal(str(payload.get("filled_qty", "0"))),
        avg_fill_price=Decimal(str(avg_price_raw)) if avg_price_raw else None,
        submitted_at=_parse_iso(payload["submitted_at"]),
        filled_at=_parse_iso(payload["filled_at"]) if payload.get("filled_at") else None,
    )


def _parse_fill(row: dict[str, Any]) -> BrokerFill:
    side_raw = row["side"]
    if side_raw not in ("buy", "sell"):
        raise BrokerError(f"unknown fill side: {side_raw!r}")
    side: Literal["buy", "sell"] = side_raw
    return BrokerFill(
        broker_order_id=str(row["order_id"]),
        broker_fill_id=str(row["id"]),
        ticker=str(row["symbol"]),
        side=side,
        qty=Decimal(str(row["qty"])),
        price=Decimal(str(row["price"])),
        fee=Decimal(str(row.get("fee", "0"))),
        currency=str(row.get("currency", "USD")),
        filled_at=_parse_iso(row["transaction_time"]),
    )


def _parse_position(row: dict[str, Any]) -> BrokerPosition:
    market_value_raw = row.get("market_value")
    return BrokerPosition(
        ticker=str(row["symbol"]),
        qty=Decimal(str(row["qty"])),
        avg_cost=Decimal(str(row["avg_entry_price"])),
        market_value=Decimal(str(market_value_raw)) if market_value_raw is not None else None,
        currency=str(row.get("currency", "USD")),
    )


def _parse_iso(value: str) -> datetime:
    """Alpaca emits ISO 8601 UTC timestamps with trailing 'Z'."""
    return datetime.fromisoformat(value.replace("Z", "+00:00"))
