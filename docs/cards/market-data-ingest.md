# Card: Market data ingest

**Pillar:** Brain (`src/tradingtool/services/market_data_service.py`) + Registry (`src/tradingtool/clients/market_data/alpaca_data.py`)
**Status:** Implemented in Plan 2 (manual invocation); Plan 6 adds APScheduler
**Spec:** Section 9 step 1 — `broker.historical_bars() → market_data_daily`

## 1. Purpose

**Universe source.** Each market's ingest run reads tickers from `market_universe` for that market (the per-market authoritative list maintained via /universe). Empty list → `ingest_job_skip_empty_universe` log line. See [`market-universe.md`](market-universe.md).

Pull daily OHLCV for every relevant ticker on a market and persist it idempotently. Backtests, strategy ticks, and snapshots all read from `market_data_daily`; they never call Alpaca directly. This service is the only writer.

## 2. Public surface

```python
from tradingtool.services import ingest_market_data

count = await ingest_market_data(
    broker=broker,  # any BaseBroker
    session=session,  # open AsyncSession; caller commits
    market_code="US",
    tickers=["SPY", "QQQ", ...],
    start=date(2025, 1, 1),
    end=date(2025, 12, 31),
)
# count = inserts + updates from ON CONFLICT DO UPDATE
```

CLI wrapper: `make ingest MARKET=US START=2025-01-01 END=2025-12-31 TICKERS=SPY,QQQ,...`.

## 3. Idempotency

PK on `market_data_daily` = `(market_code, ticker, asof)`. The service uses Postgres `INSERT … ON CONFLICT DO UPDATE` so:

- First run → INSERTs N rows
- Re-run with same window → UPDATEs the same N rows (overrides upstream corrections; bumps `ingested_at`)
- Re-run with an overlapping superset → INSERTs the new dates, UPDATEs the existing ones

This is what lets a corrected Alpaca payload heal stale rows without manual intervention.

## 4. Out of scope (in this iteration)

- **Corporate actions.** `split_coef` and `dividend` columns stay at their server defaults (1 and 0). A separate ingest in a later plan pulls Alpaca's corporate-actions endpoint and updates those columns.
- **Symbol chunking.** Alpaca's bars endpoint accepts up to ~100 symbols per request. Today's universes (8 tickers in `dual_momentum_weekly`) fit in one call; chunking is added when a strategy with a >100-symbol universe lands.
- **FX rates.** `fx_rates_daily` is empty until Plan 6 (needed for the EUR portfolio rollup; not relevant for US-only ingest).

## 5. Operational notes

- Ingest is idempotent; running it twice on the same window is safe.
- Empty result (delisted symbol, pre-IPO window) returns 0; no error.
- Logs structured lines: `ingest_market_data_ok market=US tickers=8 rows=N start=... end=...`. Grep for `ingest_market_data_empty` to find no-data windows.

## 6. Test coverage

- `tests/integration/test_market_data_ingest.py` — round-trip with Postgres
  - Insert flow
  - Replay idempotency (UPDATE, ingested_at bumped)
  - Empty result returns 0
  - Multi-ticker fan-out

Unit-tier coverage for the Alpaca data path lives in `tests/unit/test_alpaca_data.py`.

## 7. Future

- Plan 6: schedule this service per market, 30 minutes after that market's close.
- Plan 6: add corporate-actions ingest alongside (fills the split/dividend columns).
- v2: alternative data providers (Polygon, Tiingo) drop in by implementing the `AlpacaDataClient` shape (the broker layer's `historical_bars` becomes provider-agnostic via DI).
