# News Layer (Defensive) — v2 Per-Ticker Quarantine

**Pillar:** Brain (`services/news_ingest_service.py` + `services/news_action_service.py` + `services/quarantine_service.py` + `scheduler/jobs/news_ingest.py` + `scheduler/jobs/quarantine_sweep.py`) + Registry (`clients/news/`)
**Status:** v2 shipped 2026-05-18 (per-ticker quarantine); v1 was halt-only (2026-05-17, superseded)
**Spec:** the news quarantine design spec (not published)

## 1. Purpose

Tripwire that blocks buys on any (strategy, ticker) pair whose ticker appears in a breaking news event. News is polled from Alpaca every 60 seconds. Zero recurring cost; no directional LLM classification (deferred to v2 of this layer).

v1 (superseded) halted the entire strategy on a news event. v2 quarantines only the affected ticker(s) for 24 hours, leaving the rest of the strategy's universe tradeable.

## 2. Public surface

- Scheduler job: `news_ingest` (60s interval).
- Scheduler job: `quarantine_sweep` (5-min interval) — expires stale quarantine rows.
- Table: `ticker_quarantines` — one row per active (strategy, ticker) block.
- Table: `news_events` — audit log + dedup for all received events.
- SSE event: `ticker_quarantine_changed` (key = strategy_name). Deprecated legacy: `news_action_taken`.
- Dashboard alert kind: `ticker_quarantined`.
- API endpoint: `GET /strategies/{name}/quarantines` → `QuarantineListResponse`.
- No new write endpoints; quarantine rows are managed exclusively by `news_action_service` and `quarantine_sweep`.

## 3. Lifecycle

| Event | Effect |
|---|---|
| Job tick (every 60s) | Compute `symbols = ⋃(resolve_strategy_class(s.name).universe for all strategies)`, `since = max(received_at)`, fetch from Alpaca, persist new rows (dedup on `(provider, provider_event_id)`), evaluate policy. |
| Policy decision | Per event + per overlapping (strategy, ticker) pair: UPSERT `ticker_quarantines` row with `expires_at = received_at + 24h`. |
| Quarantine active | `signals_to_orders` drops buy signals whose ticker is in the quarantined set. Sell/exit signals pass through. |
| Sweep job (every 5 min) | `DELETE FROM ticker_quarantines WHERE expires_at <= now()`. Publishes `ticker_quarantine_changed` SSE event for each affected strategy. |
| Operator unhalt | No action needed on the quarantine — it expires automatically. Strategy halt (if operator-triggered separately) is unrelated to quarantine. |

## 4. Execution-engine gate

`signals_to_orders` accepts a required `quarantined_tickers: set[str]` kwarg.

- **Buys** whose ticker is in the set are dropped before risk caps run.
- **Sells / exits** pass through unconditionally (defensive: don't trap open positions).

The caller (`execute_strategy_tick`) pre-fetches the quarantined set for the strategy per tick via `quarantine_service.get_quarantined_set`. Backtest callers pass `set()`.

## 5. Decisions (resolved in spec)

- **Per-ticker, not per-strategy** — v1's strategy-halt blocked the entire strategy when only one ticker was news-affected. v2 surgical: block only the affected ticker.
- **UPSERT on (strategy_name, ticker)** — if a second event re-triggers the same pair, extends `expires_at` rather than creating a duplicate. `started_at` is INSERT-only.
- **24h quarantine window** — same as v1's strategy cooldown; tunable in `news_action_service._QUARANTINE_WINDOW`.
- **No LLM classification** — recurring cost target is zero; all news quarantines.
- **No `on_news_event` strategy callback** — policy centralized in `news_action_service`.
- **Universe is read from the strategy CLASS** via `resolve_strategy_class(name).universe`, not from `strategies.config`.
- **Sells always pass** — trapping an open position behind a news block is riskier than allowing a defensive exit.

## 6. Gotchas

- **Alpaca returns `id` as int** but we store as `String(128)` for forward-compat. The cast (`str(item["id"])`) is in `_parse_item` in `clients/news/alpaca_news.py`.
- **`since` derives from received_at, not published_at.** A slow ingest gap doesn't lose events.
- **The job MUST commit its own session** when called without one (the `_run` helper handles this).
- **`quarantine_service.get_quarantined_set` filters by `expires_at > now()`** — rows that the sweep hasn't cleaned yet are still filtered correctly.
- **`NewsClient` Protocol does NOT declare `close()`.** The job typed its owned-client local as `AlpacaNewsClient` (concrete) so it can call `close()`.
- **Rollout from v1:** strategies halted by the v1 news layer may still have `status='halted'`. Run `scripts/unhalt_news_halted_strategies.py --yes` once after migration 0007 to flip them back to enabled. The corresponding ticker quarantine rows are NOT backfilled (the news events are old; the window has likely expired).

## 7. Public API

| Function | Where | Notes |
|---|---|---|
| `AlpacaNewsClient.fetch_since(symbols, since, limit)` | `clients/news/alpaca_news.py` | REST poll; short-circuits on empty symbols. |
| `ingest_since(session, client, symbols, since, limit)` | `services/news_ingest_service.py` | Persist with dedup; returns inserted rows only. |
| `apply_actions(session, new_events)` | `services/news_action_service.py` | Policy core; UPSERT quarantine rows; returns results. |
| `quarantine_ticker(session, *, strategy_name, ticker, expires_at, source, reason, ...)` | `services/quarantine_service.py` | UPSERT one row; caller commits. |
| `list_active(session, *, strategy_name?)` | `services/quarantine_service.py` | All non-expired rows; optional strategy filter. |
| `get_quarantined_set(session, *, strategy_name)` | `services/quarantine_service.py` | Flat `set[str]` — what the execution engine needs. |
| `news_ingest_job(session?, client?)` | `scheduler/jobs/news_ingest.py` | Tick orchestrator (60s). |
| `quarantine_sweep_job(session?)` | `scheduler/jobs/quarantine_sweep.py` | Expiry cleanup (5 min). |

## 8. Test coverage

- `tests/unit/test_alpaca_news_client.py` — parse + empty + ISO + short-circuit (4 cases)
- `tests/integration/test_news_ingest_service.py` — persist + dedup + empty-symbols short-circuit (3 cases)
- `tests/integration/test_news_action_service.py` — universe-match, held-match, no-overlap, multi-ticker, upsert-extend (5 cases)
- `tests/integration/test_quarantine_service.py` — upsert, is_quarantined, list_active, get_quarantined_set, expiry (5 cases)
- `tests/integration/test_news_ingest_job.py` — full cycle + quarantine written (2 cases)
- `tests/integration/test_quarantine_sweep_job.py` — expired rows deleted + SSE published (2 cases)
- `tests/unit/test_signals_to_orders.py` — quarantine gate: buy dropped, sell passes (2 cases)
- `tests/integration/test_dashboard_endpoint.py` — `ticker_quarantined` alert renders
- `frontend/e2e/quarantine.spec.ts` — seeded quarantine renders dashboard alert + strategy tab

## 9. Future (v3 deltas)

- **LLM classifier**: add `classification` JSONB column to `news_events`, add `services/news_classifier.py` (Claude Haiku), pre-filter quarantines to bearish-only.
- **Auto-exits**: directional judgment unlocks defensive selling on bearish signals.
- **WebSocket streaming**: lower-latency than polling once we need sub-60s reaction.
- **`/news` page**: filterable feed UI.
- **Per-strategy news config**: e.g., `strategies.news_filters` JSONB for category-based quarantine rules.
- **`close()` on Protocol**: add `async def close()` to `NewsClient` so the orchestrator can use `NewsClient | None` typed locals.
