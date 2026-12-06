# Card: Editable Market Universe

**Pillar:** Brain (`services/market_universe_service.py`) + Store (`models/market_universe.py`)
**Status:** Implemented (2026-05-16)
**Spec:** the editable universe design spec (not published)

## 1. Purpose

`market_universe` is the per-market authoritative ticker list. The ingest job pulls bars for exactly the tickers in this table; the execution engine refuses any tick whose strategy declares a ticker missing from the matching market's universe. Operators edit via `/universe`; every add/remove is auditable and broadcasts a `universe_changed` SSE event.

## 2. Schema

| Table | Columns |
|---|---|
| `market_universe` | `(market_code FK→markets.code ON DELETE CASCADE, ticker)` composite PK; `created_at`; `created_by` |
| `market_universe_history` | `id BIGINT PK`; `market_code` (indexed); `ticker`; `action ∈ {add, remove}` (CHECK); `changed_at`; `changed_by`; `reason` |

Migration `0004_market_universe.py` is **schema-only** — the seed lives in `scripts/onboard_strategies.py` via `market_universe_service.seed_from_strategies` (keeps the test DB clean and the publisher-cleanup helper functional).

## 3. Service surface

```
market_universe_service
├── get_universe(session, market_code) -> list[str]
├── list_universe(session, market_code) -> list[UniverseTickerRow]   # rich rows for UI
├── is_subset(session, market_code, tickers) -> (ok, missing)
├── add_ticker(session, *, market_code, ticker, changed_by, reason, broker, skip_broker_probe=False) -> UniverseChange
├── remove_ticker(session, *, market_code, ticker, changed_by, reason) -> UniverseChange
└── seed_from_strategies(session) -> list[UniverseChange]
```

`UniverseRemoveConflict` carries the sorted list of conflicting strategy names; the API maps it to 409.

## 4. Boundaries

- **Ingest** (`scheduler/jobs/ingest.py::universe_for_market`) reads from this service — a removed ticker is silently dropped from the next ingest run.
- **Execution engine** (`execution_engine.py::check_pre_trade`) calls `is_subset` after the cash/live-mode gates; returns `RejectionReason.GATE_UNIVERSE_NOT_SUBSET` on mismatch. Order persists with that rejection reason.
- **Onboarding** (`scripts/onboard_strategies.py`) calls `seed_from_strategies` so any newly-deployed strategy's tickers land in the table. Idempotent.
- **API** (`api/system.py`) wraps the service for the four endpoints below.

## 5. API surface

| Endpoint | Notes |
|---|---|
| `GET /universe/{market}` | `UniverseResponse` extended with per-entry `used_by: list[str]` + `allow_remove: bool`. 404 if market unknown. |
| `POST /universe/{market}/tickers` | Body `{ticker, changed_by, reason}`. 422 on `ticker_invalid_format`/`ticker_not_found`/`ticker_inactive`/`ticker_not_tradable`; 409 `ticker_already_in_universe`; 400 `market_unknown`. |
| `DELETE /universe/{market}/tickers/{ticker}` | Body `{changed_by, reason}`. 409 `{detail: {code: "ticker_in_use", conflicting_strategies: [...]}}` when a registered strategy declares the ticker; 404 `ticker_not_in_universe`. |
| `GET /universe/{market}/history` | `?limit=` (1..200, clamped, default 50). Newest first. |

The broker probe in `add_ticker` calls `AlpacaBroker.get_asset` (`GET /v2/assets/{symbol}`); 404 → `NotFoundError` → 422 `ticker_not_found`. Asset must have `status="active"` AND `tradable=True`.

## 6. Realtime

Every write publishes `universe_changed` with `key=market_code` via the realtime bus. Frontend invalidates `["universe", market_code]` and `["universe", market_code, "history"]`.

## 7. Frontend

`pages/Universe.tsx` composes:
- Per-market `Tabs`
- `UniverseRow` — one row per ticker; Remove disabled+tooltip when `allow_remove=false`
- `UniverseAddModal` — modal with ticker/who/reason fields, inline `ApiError` body surface
- `UniverseHistoryCard` — collapsed by default, lazy-loaded on expand

API client: `frontend/src/api/universe.ts`. Hooks: `frontend/src/api/hooks/useUniverse.ts` (replaces the old read-only `useUniverse` in `useSystem.ts`).

## 8. Test coverage

- `tests/unit/test_market_universe_service.py` — ticker-format validation
- `tests/integration/test_universe_api.py` — extended GET + POST happy/422/409 + DELETE happy/conflict/orphan/404 + history clamp/order
- `tests/integration/test_ingest_uses_market_universe.py` — ingest source-swap
- `tests/integration/test_pretrade_subset_check.py` — pre-trade refuses on subset violation; session=None bypass
- `tests/integration/test_seed_from_strategies.py` — idempotency + missing-market defensive skip
- `tests/integration/test_alpaca_get_asset.py` — broker probe 200/404/auth
- `frontend/src/components/universe/__tests__/` — 8 vitest cases for the 3 UI components

## 9. Known limitations (v1)

- No authentication; `changed_by` is caller-supplied and untrusted (same as Settings write-path).
- No background ticker revalidation. Delistings require manual removal.
- The subset check loops `strategy.markets`; v1 strategies have a single market each.
- No bulk import / CSV upload.
- No per-ticker notes column, tags, or asset-class metadata.

## 10. Future

- Background "is the symbol still active?" reconciler.
- Bulk import from CSV.
- Per-strategy `universe_per_market` mapping (would refine the subset check semantics for multi-market strategies).
