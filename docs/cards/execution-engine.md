# Card: Execution Engine

**Pillar:** Brain (`src/tradingtool/services/execution_engine.py` + `risk_service.py`)
**Status:** Implemented in Plan 5
**Spec:** Sections 9 (Data Flow step 3), 12 (Execution Engine), 14.3 (Halt — partial)

## 1. Purpose

The execution engine is the **only** code that calls broker mutating methods. Strategies emit `Signal` objects (intent); the engine converts intent into concrete `Order` objects, applies risk caps + pre-trade checks, submits to the broker, and persists the result. Backtest uses the same `signals_to_orders` function (with `sizing_prices = next-day open` instead of `last close`) so the share-count math stays aligned.

## 2. Public surface

```python
from tradingtool.services import execute_strategy_tick
from tradingtool.services.execution_engine import (
    signals_to_orders,  # pure; used by backtest + live
    submit_orders,  # async; broker submission + persistence
    PreTradeContext,
)

# Operator usage (CLI: `make run-tick STRATEGY=... ASOF=...`)
async with AlpacaBroker(mode="paper") as broker:
    async with get_session() as session:
        orders = await execute_strategy_tick(
            strategy=DualMomentumWeekly(),
            asof=date(2025, 7, 4),
            session=session,
            broker=broker,
            market_data=DBMarketDataSource(session=session),
            settings=get_settings(),
        )
        await session.commit()
```

## 3. Two-layer split

| Layer | Function | Purpose | I/O |
|---|---|---|---|
| Pure | `signals_to_orders` | Diff math + risk caps → `list[Order]` | None |
| Async | `submit_orders` | Pre-trade gate + broker submit + DB updates | Broker + DB |

This split is what lets backtest reuse the order generation without paying for I/O it doesn't need.

## 4. Risk caps (v1)

| Cap | Enforced in | Rejection reason |
|---|---|---|
| `max_position_pct` | `apply_risk_caps` | `RISK_POSITION_CAP` |
| `max_gross_exposure` | `apply_risk_caps` | `RISK_GROSS_EXPOSURE_CAP` |
| Cash sufficiency | `apply_risk_caps` | `RISK_CASH_INSUFFICIENT` |
| `max_sector_pct` | — *deferred* (no sector metadata) | — |
| `max_daily_loss_pct` | — *deferred* (EOD halt trigger, Plan 6) | — |

## 5. Pre-trade gates (v1)

| Gate | Mode | Rejection reason |
|---|---|---|
| Strategy halted | both | `GATE_STRATEGY_HALTED` |
| `LIVE_TRADING_ENABLED` | live | `GATE_LIVE_TRADING_DISABLED` |
| `SYSTEM_MAX_LIVE_STRATEGIES` | live | `GATE_SYSTEM_LIVE_STRATEGY_LIMIT` |
| Market open | both | `PRE_MARKET_CLOSED` |

The gate runs ONCE per tick — its result applies uniformly to every order in that tick.

- **Per-ticker quarantine gate.** `signals_to_orders` accepts a required
  `quarantined_tickers: set[str]` kwarg. Buys whose ticker is in the set
  are dropped before risk caps run; sells/exits pass through. The
  caller (`execute_strategy_tick`) pre-fetches the set per tick via
  `quarantine_service.get_quarantined_set`. Backtest callers pass `set()`.
  See [`cards/news-layer.md`](news-layer.md) for the writer side.

## 6. Idempotency

`client_order_id = f"{strategy}-{asof}-{ticker}-{side}-{seq}"`. The seq counter disambiguates multiple orders for the same (ticker, side) within one tick. Submitting the same `client_order_id` returns Alpaca's existing `broker_order_id` rather than double-filling.

## 7. Persistence

| Table | When written | What |
|---|---|---|
| `signals` | After `strategy.generate_signals` | One row per emitted signal — the audit trail of intent |
| `orders` | After `signals_to_orders` | One row per order, including rejected ones |
| `orders` (UPDATE) | After each broker submit | status: submitting → open / rejected / failed |

Rejected orders are deliberately persisted so the audit trail captures *why* the engine refused to send something.

## 8. Test coverage

- `tests/unit/test_risk_service.py` — risk-cap branches on synthetic orders
- `tests/unit/test_signals_to_orders.py` — diff math + signal-type handling + reconciliation
- `tests/unit/test_pre_trade_checks.py` — gate matrix (halt / live-enabled / strategy-count / market-open)
- `tests/integration/test_execution_persistence.py` — signals + orders DB round-trips
- `tests/unit/test_submit_orders.py` — broker submission + retry / failure paths (fake broker)
- `tests/integration/test_execute_strategy_tick.py` — full end-to-end with mocked AlpacaHTTP + real DB

## 9. Future

- **Plan 6 wires `execute_strategy_tick` to the scheduler.** Each strategy's cadence + market calendar drives invocation.
- **Plan 6 adds `poll_open_orders` job.** Polls `orders` with `status='open'`, calls `broker.get_fills_since`, appends fills, recomputes positions, updates order status to `filled` / `partial`.
- **Plan 6 adds EOD snapshot.** Computes daily PnL, enforces `max_daily_loss_pct` → flips `strategy.status='halted'` automatically.
- **Plan 7 wires Promotion.** Operator clicks "Promote to live" → strategy.mode flips → next tick uses live broker.
- **Per-strategy cash ledger.** Today `execute_strategy_tick` uses `strategies.capital_allocated` as the equity basis (with a $10k fallback for un-funded paper strategies). The drift monitor (Plan 7) needs a proper per-strategy cash ledger that decrements on buy fills and increments on sell fills — deferred until the snapshot pipeline lands.
