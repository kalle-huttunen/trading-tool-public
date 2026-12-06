# Card: Broker — Alpaca

**Pillar:** Registry (`src/tradingtool/clients/brokers/`)
**Status:** Implemented in Plan 2
**Spec:** Sections 5 (Architecture), 9 (Data Flow step 1), 12 (Execution Engine — surface only)

## 1. Purpose

`BaseBroker` is the trading-side seam: strategies emit `Signal` objects (intent); only the execution engine calls broker mutating methods. This card describes the Alpaca v1 occupant of that seam.

## 2. Public surface

```python
from tradingtool.clients.brokers import AlpacaBroker, BaseBroker

# Construct paper or live (separate credentials per environment)
async with AlpacaBroker(mode="paper") as broker:
    bars = await broker.historical_bars(["SPY"], start=..., end=...)
    is_open = await broker.is_market_open()
    account = await broker.get_account()
    # Trading endpoints (orders / cancellations / positions / fills)
    order_id = await broker.submit_order("SPY", "buy", Decimal("10"), "market")
    status = await broker.get_order(order_id)
```

Every method maps to one Alpaca v2 endpoint (1:1; no business logic in the client). See `clients/brokers/alpaca.py` for the full table.

## 3. Composition

`AlpacaBroker` composes two `AlpacaHTTP` instances under the hood:

| Sub-client | Base URL | Endpoints |
|---|---|---|
| trading | `paper-api.alpaca.markets` or `api.alpaca.markets` (per `mode`) | `/v2/orders`, `/v2/account`, `/v2/positions`, `/v2/clock`, `/v2/account/activities/FILL` |
| data (via `AlpacaDataClient`) | `data.alpaca.markets` | `/v2/stocks/bars` |

Both share the same auth headers (`APCA-API-KEY-ID`, `APCA-API-SECRET-KEY`) and the same retry policy (tenacity, exponential backoff on 429 + 5xx, bounded by an asyncio semaphore).

## 4. Failure handling

| HTTP outcome | Exception | Retried? |
|---|---|---|
| 200 / 204 | — | — |
| 401 / 403 | `AuthError` | No (credentials are wrong) |
| 429 | `RateLimitError` | Yes (exponential backoff up to `ALPACA_MAX_RETRIES`) |
| 5xx, network drop | `BrokerUnavailable` | Yes |
| 4xx (other) on `POST /v2/orders` | `OrderRejected` | No (request will fail again) |
| 404 on `DELETE /v2/orders/{id}` | (swallowed) | — (order is already terminal) |

Tenacity-driven retries live in `AlpacaHTTP`, not in `AlpacaBroker`. The broker only adds the OrderRejected translation on the `submit_order` path.

## 5. Operational notes

- **Mode flip = restart.** Paper and live are different `AlpacaBroker` instances; promoting a strategy (Plan 7) instantiates a live broker alongside the paper one. There's no in-place `broker.set_mode()`.
- **Concurrency cap** = `ALPACA_MAX_CONCURRENT_REQUESTS` (default 4). Raise only after raising retries first — bursting past Alpaca's rate budget compounds 429s.
- **Client order ID.** `submit_order(client_order_id=...)` is an idempotency token; the execution engine uses `f"{strategy}-{asof}-{leg}"` so a crash-and-restart mid-tick doesn't double-submit.

## 6. Test coverage

- `tests/unit/test_alpaca_http.py` — retry policy, status mapping, semaphore
- `tests/unit/test_alpaca_data.py` — pagination, NYC date normalization
- `tests/unit/test_alpaca_broker.py` — every trading endpoint shape

All unit tests use `httpx.MockTransport`; no network, no Alpaca account required.

## 7. Future

- Plan 5 wires `AlpacaBroker.submit_order` into the execution engine.
- Plan 6 wires `AlpacaBroker.historical_bars` into the EOD ingest job (today: manual via `make ingest`).
- v2: a sibling `IBKRBroker` will implement `BaseBroker` for EU markets.
