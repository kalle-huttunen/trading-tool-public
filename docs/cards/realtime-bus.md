# Realtime Bus Card

> Spec: the SSE realtime design spec (not published)
> Plan: the SSE realtime implementation plan (not published)

## What

A push-based realtime channel that auto-refreshes the UI when newsworthy state
changes. Postgres LISTEN/NOTIFY as the pub/sub bus; one SSE endpoint
(`GET /events`); a single `<RealtimeProvider>` at the React root that invalidates
matching React Query keys on receipt.

## Why

Operator UX: dashboard equity tiles + strategy cards + alerts reflect changes
within ~1 s of the underlying write instead of waiting up to 60 s for the next
React Query background refetch. Settings flips across tabs feel instant.

## How

- **Publishers** (5 sites): call `realtime_bus.publish(session, type, key=...)`
  inside their existing transaction. NOTIFY is transactional — events fire only
  on commit.
- **SSE endpoint** (`api/events.py`): opens a dedicated `asyncpg` connection per
  subscriber, LISTENs on `tradingtool_events`, drains into an `asyncio.Queue`,
  emits as `data: <json>\n\n`. Emits `: keepalive\n\n` every 15 s idle. The
  generator uses `asyncio.wait({anext_task, keepalive_timer}, FIRST_COMPLETED)`
  with a single long-running anext task that survives keepalives — cancelling
  the anext on keepalive timeout would close the underlying asyncpg connection
  (a real bug that was fixed during implementation; see commit 9f0ec57).
- **Frontend** (`api/realtime.tsx`): one EventSource per tab; static
  `type → invalidateQueries(keys)` handler map. Pages don't know SSE exists.
  Status context (`useRealtimeStatus`) drives the TopBar `· STREAM` chip.

## Event taxonomy

| Type | Publisher | Key | Frontend invalidates |
|---|---|---|---|
| `snapshot_written` | scheduler/jobs/snapshot.py::_snapshot_strategy | strategy name | `["dashboard"]`, `["strategies"]`, `["strategies", key]` |
| `fills_polled` | scheduler/jobs/poll.py::poll_open_orders_job (only when ≥1 fill) | null | `["strategies"]` |
| `strategy_halted` | scheduler/jobs/drift.py::_run | strategy name | `["dashboard"]`, `["strategies"]`, `["strategies", key]` |
| `system_kill_engaged` | services/system_kill_switch.py::engage_live_kill_switch | null | `["dashboard"]`, `["health"]` |
| `setting_changed` | services/runtime_settings_service.py::set_setting | setting key | `["settings"]`, `["settings", "history", key]`, `["health"]` |
| `universe_changed` | services/market_universe_service.py::{add,remove}_ticker | market_code | `["universe", key]`, `["universe", key, "history"]` |
| `news_action_taken` | services/scheduler/jobs/news_ingest.py::apply_actions | strategy name | `["dashboard"]`, `["strategies"]`, `["strategies", key]` |

The `["health"]` invalidation on `setting_changed` is critical: the HealthPill's
"· LIVE" trading-mode chip depends on `data.live_trading_enabled` from `/health`,
so toggling that setting must refresh `/health` to flip the chip across tabs.

## TopBar indicators

| Chip | Source | Meaning |
|---|---|---|
| `· LIVE` | HealthPill (data.live_trading_enabled) | Trading mode is live (high-stakes safety signal) |
| `· STREAM` | useRealtimeStatus() === "open" | SSE bus is connected |

The two chips intentionally use different labels to avoid confusion.

## Files

- `src/tradingtool/services/realtime_bus.py` — `publish()`, `listen_loop()`, `ALLOWED_EVENT_TYPES`
- `src/tradingtool/api/events.py` — `GET /events` SSE endpoint
- `frontend/src/api/realtime.tsx` — `RealtimeProvider`, `EVENT_HANDLERS`, `useRealtimeStatus`
- `frontend/src/components/TopBar.tsx` — `· STREAM` chip wired to `useRealtimeStatus`

## Known limits (v1)

- No replay on reconnect; React Query's 60-s background refetch catches up.
- No auth (matches the rest of the API).
- One postgres connection per browser tab — scales to ~50 tabs at default `max_connections=100`.
- All subscribers receive all events; no filtering.
- Same tab that issued a POST gets the event back too (harmless: React Query coalesces in-flight refetches).
- Integration tests connect `listen_loop()` to the test DB by way of the conftest's `_apply_migrations` fixture, which sets `Settings.postgres_db = postgres_test_db` for the whole test session. NOTIFY does not cross database boundaries, so the listener and publisher have to share a DB; that redirect is how they do it without a per-call escape hatch on `listen_loop()`.

## Test coverage

- `tests/unit/test_realtime_bus.py` — publish() format + allowlist enforcement (4 tests)
- `tests/integration/test_realtime_bus.py` — publish/listen roundtrip + transactional NOTIFY (2 tests)
- `tests/integration/test_events_endpoint.py` — SSE happy path + keepalive regression + multi-subscriber + disconnect cleanup (4 tests)
- `tests/integration/test_realtime_publishers.py` — per-call-site event firing (5 tests; each test cleans up its committed rows via a helper)
- `frontend/src/api/__tests__/realtime.test.tsx` — handler-map invalidations + unknown-type ignore + unmount + status hook (8 tests)
