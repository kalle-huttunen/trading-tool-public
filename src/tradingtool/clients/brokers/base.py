"""Broker abstraction.

The execution engine (Plan 5) and the market-data service (Plan 2)
depend on this Protocol; concrete brokers (`alpaca.py`, future `ibkr.py`)
implement it. This is the seam that lets paper and live trade through
the same code path with different credentials and that lets a future
IBKR (or paper-only) broker drop in without touching strategy or
service code.

Vocabulary: brokers return broker-shaped DTOs (`BrokerOrderStatus`,
`BrokerFill`, `BrokerPosition`, `BrokerAccount`, `HistoricalBar`).
These are NOT the domain `Order` / `Fill` / `Position` schemas in
`tradingtool.schemas` — those use our internal BIGSERIAL PKs. The
execution engine and reconciler (Plan 5) translate broker → domain.

Failure model: every method MUST raise a subclass of `BrokerError`
on failure (never bare `RuntimeError` / `httpx.HTTPError`). Tenacity
retries on `RateLimitError` + `BrokerUnavailable`; everything else
surfaces immediately.
"""

from datetime import date, datetime
from decimal import Decimal
from typing import Literal, Protocol, runtime_checkable

from pydantic import BaseModel, ConfigDict

BrokerMode = Literal["paper", "live"]
TimeInForce = Literal["day", "gtc"]
OrderSide = Literal["buy", "sell"]
OrderTypeLiteral = Literal["market", "limit"]

BrokerOrderState = Literal[
    "new",
    "partially_filled",
    "filled",
    "canceled",
    "rejected",
    "expired",
    "pending_cancel",
]


class HistoricalBar(BaseModel):
    """One OHLCV bar as returned by a broker's historical-data endpoint.

    `asof` is the trading session date in the market's local timezone
    (e.g., 2025-06-02 for the NYSE session of Jun 2 2025). Vendors that
    return UTC timestamps must be normalized by the data client before
    constructing this DTO; downstream consumers compare on `asof` and
    must not need to know about timezones.
    """

    model_config = ConfigDict(frozen=True)

    ticker: str
    asof: date
    open: Decimal
    high: Decimal
    low: Decimal
    close: Decimal
    volume: int


class BrokerAccount(BaseModel):
    """A broker account snapshot. Money is Decimal."""

    model_config = ConfigDict(frozen=True)

    cash: Decimal
    equity: Decimal
    buying_power: Decimal
    currency: str


class BrokerPosition(BaseModel):
    """A position as the broker reports it. Used for reconciliation
    against our derived `positions` table, NOT for direct write."""

    model_config = ConfigDict(frozen=True)

    ticker: str
    qty: Decimal
    avg_cost: Decimal
    market_value: Decimal | None = None
    currency: str


class BrokerOrderStatus(BaseModel):
    """An order's status as reported by a broker.

    Keyed by the broker's opaque order id (`broker_order_id`), NOT by
    our internal `orders.id` BIGSERIAL PK. The execution engine maps
    one to the other.
    """

    model_config = ConfigDict(frozen=True)

    broker_order_id: str
    status: BrokerOrderState
    filled_qty: Decimal
    avg_fill_price: Decimal | None = None
    submitted_at: datetime
    filled_at: datetime | None = None


class BrokerAsset(BaseModel):
    """Asset metadata returned by the broker's symbol-lookup endpoint."""

    model_config = ConfigDict(frozen=True)

    symbol: str
    asset_class: str  # "us_equity" | "crypto" | ...
    exchange: str
    status: str  # "active" | "inactive"
    tradable: bool


class BrokerFill(BaseModel):
    """A fill event as the broker reports it.

    `broker_fill_id` is the dedup key for fill polling — the reconciler
    polls `get_fills_since(ts)` and inserts only rows whose
    `broker_fill_id` is unseen. Without this, a single broker fill could
    be inserted multiple times across polls.
    """

    model_config = ConfigDict(frozen=True)

    broker_order_id: str
    broker_fill_id: str
    ticker: str
    side: OrderSide
    qty: Decimal
    price: Decimal
    fee: Decimal
    currency: str
    filled_at: datetime


@runtime_checkable
class BaseBroker(Protocol):
    """Async broker interface — the trading-side seam.

    `name`: stable identifier (e.g. "alpaca"). Stored in logs.
    `mode`: which kind of money this broker instance handles (paper / live).
      Paper and live are two separate broker instances with different
      credentials and different base URLs.

    The data-side method (`historical_bars`) lives on the same Protocol
    per spec section 9 step 1: "broker.historical_bars() → market_data_daily".
    A concrete broker may compose a dedicated data client internally
    (Alpaca does — see `AlpacaBroker`).
    """

    name: str
    mode: BrokerMode

    async def historical_bars(
        self,
        tickers: list[str],
        start: date,
        end: date,
    ) -> list[HistoricalBar]: ...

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
        """Submit an order; return the broker's opaque order id.

        `client_order_id` is an idempotency token: re-submitting the same
        `client_order_id` after a network blip should return the existing
        broker_order_id, not create a duplicate. Required for crash-recovery
        in the execution engine (Plan 5).
        """
        ...

    async def cancel_order(self, broker_order_id: str) -> None: ...

    async def get_order(self, broker_order_id: str) -> BrokerOrderStatus: ...

    async def get_fills_since(self, since: datetime) -> list[BrokerFill]: ...

    async def get_account(self) -> BrokerAccount: ...

    async def list_positions(self) -> list[BrokerPosition]: ...

    async def is_market_open(self) -> bool: ...

    async def get_asset(self, symbol: str) -> BrokerAsset | None:
        """Return asset metadata for the symbol, or None if unknown.

        Implementations MUST distinguish 'symbol not found' (return None)
        from 'API/auth error' (raise). Callers depend on this to decide
        whether a 422 vs 502 is appropriate.
        """
        ...

    async def close(self) -> None:
        """Release underlying resources (httpx clients, etc.).

        Concrete brokers SHOULD also implement `__aenter__` / `__aexit__`
        so callers can use `async with` (callable from CLI scripts that
        otherwise leak the httpx connection pool).
        """
        ...
