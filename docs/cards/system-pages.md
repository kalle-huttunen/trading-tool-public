# Card: System Pages (Universe + Markets + Settings)

**Pillar:** Gateway (`api/system.py`) + Interface (`frontend/src/pages/{Universe,Markets,Settings}.tsx`)
**Status:** Implemented in Plans 13 + 17 + editable-universe
**Spec:** Section 16 (Frontend Pages — Universe, Markets, Settings rows)

## 1. Purpose

The last three pages in the spec. Universe shows which tickers have been ingested per market. Markets shows the registered markets + their last-ingest dates. Settings shows current values (sensitive ones masked) **and**, from Plan 17, provides a write path for the two runtime-settable keys.

## 2. API surface

| Endpoint | Returns |
|---|---|
| `GET /universe/{market_code}` | `UniverseResponse` — tickers + bar counts + last asof; per-entry `used_by: list[str]` + `allow_remove: bool`; 404 if market unknown |
| `POST /universe/{market_code}/tickers` | `AddTickerResponse` — body `{ticker, changed_by, reason}`; 422 on `ticker_invalid_format`/`ticker_not_found`/`ticker_inactive`/`ticker_not_tradable`; 409 `ticker_already_in_universe`; 400 `market_unknown` |
| `DELETE /universe/{market_code}/tickers/{ticker}` | `RemoveTickerResponse` — body `{changed_by, reason}`; 409 with `conflicting_strategies` populated; 404 if absent |
| `GET /universe/{market_code}/history` | `UniverseHistoryResponse` — `?limit=` (1..200, default 50), newest first |
| `GET /markets` | `list[MarketRow]` joined with per-market last-ingest asof from `market_data_daily` |
| `GET /settings` | `SettingsResponse` — per-row: `writable`, `effective_source` (`"env"` or `"system_settings"`), `updated_by`, `updated_at`; secrets show `••• set` / `(unset)` with `sensitive=true` |
| `POST /settings/{key}` | Writable allowlist: `live_trading_enabled`, `live_kill_engaged`, `system_max_live_strategies`. Body: `{value, changed_by, reason}`. 400 `not_writable` if key not in allowlist; 422 on type/length error; 200 with optional `warning` field when the new cap is below the current live-strategy count |
| `GET /settings/history` | Query params: `?key=&limit=` (default 50, clamped to 200). Returns most-recent-first audit rows from `system_settings_history` |

**runtime-settings-service seam:** the pre-trade gate (`execution_engine.py`), pre-open health check (`jobs/health.py`), and `/health` endpoint all consult `runtime_settings_service` when a DB session is available; they fall back to the env-cached value for legacy `session=None` callers. This means a DB write via POST /settings/{key} takes effect for all subsequent requests without a restart.

**v1 trust limitation:** `changed_by` is caller-supplied and untrusted, matching the `PromoteRequest.by` pattern. No auth layer in v1.

## 3. Pages

| Page | Notes |
|---|---|
| `/universe` | Tabs per market (reuses Plan 10 `Tabs`); per-tab table of tickers with Remove button (disabled when `allow_remove=false`); Add Ticker modal; UniverseHistoryCard per market |
| `/markets` | Plain registry table |
| `/settings` | Coordinator with read-only env table (`SettingsReadOnlyTable`, `writable=false` rows), writable forms (`WritableSettingForm` for `live_trading_enabled`, `live_kill_engaged`, and `system_max_live_strategies`), and collapsible history cards (`SettingsHistoryCard`) |

## 4. Test coverage

- `tests/integration/test_system_endpoints.py` — universe + 404 + markets last-ingest aggregation + settings mask
- `tests/integration/test_settings_write_api.py` — POST/GET endpoints + history pagination
- `tests/integration/test_settings_runtime_gates.py` — DB writes reach the pre-trade gate and /health without restart

## 5. Future

- Live broker reachability probe on `/markets` (today: not shown — added via `?probe=true` in Plan 15)
- Editable system universe per market — **implemented** ([`market-universe.md`](market-universe.md))
- FX rate display on `/markets` — landed in Plan 16
- Auth layer for `changed_by` — v2
