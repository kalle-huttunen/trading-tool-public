# Architecture

> **AI entry point:** read this first when working on the trading-tool.

## System Overview

Trading-tool is a personal-grade systematic trading platform that runs algorithmic strategies on US equities + ETFs through Alpaca. Strategies graduate from paper to live trading only through a manual evidence-based promotion gate. EU markets and a second broker are designed in but deferred to v2.


## 7-Pillar Layout

The critical seam: **strategies emit `Signal` objects (intent); only the execution engine talks to brokers**. This is what keeps backtest, paper, and live behaviorally identical.

## Reading Order by Intent

| If you're working on... | Read in order |
|---|---|
| The plumbing (db, settings, app) | `src/tradingtool/settings.py` → `db.py` → `main.py` |
| Schema changes | `src/tradingtool/models/` → `alembic/versions/` → run `make migrate` |
| A new strategy | spec Section 7 → `src/tradingtool/strategies/` (one file) |
| Backtest engine | spec Section 11 → `src/tradingtool/services/backtest/` (Plan 4) |
| Execution engine | spec Section 12 → `src/tradingtool/services/execution_engine.py` (Plan 5) |
| Scheduler | spec Section 13 → `src/tradingtool/services/scheduler/` (Plan 6) |
| Promotion gate | spec Section 14 → `src/tradingtool/services/promotion_service.py` (Plan 7) |

## Cards Index

Cards (one per subsystem, 7-section template) populated as plans land:

- [`cards/broker-alpaca.md`](cards/broker-alpaca.md) — Alpaca client wrapper, paper vs live URL flip (Plan 2 ✓)
- [`cards/market-data-ingest.md`](cards/market-data-ingest.md) — Daily OHLCV ingest service (Plan 2 ✓)
- [`cards/strategy-framework.md`](cards/strategy-framework.md) — Plugin contract, auto-discovery, reference strategy (Plan 3 ✓)
- [`cards/backtest-engine.md`](cards/backtest-engine.md) — Loop shape, fill simulation, metrics, persistence (Plan 4 ✓)
- [`cards/execution-engine.md`](cards/execution-engine.md) — Signal → order pipeline, risk caps, pre-trade checks (Plan 5 ✓)
- [`cards/scheduler.md`](cards/scheduler.md) — Job catalog, calendars, fill reconciliation, EOD snapshots + auto-halt (Plan 6 ✓)
- [`cards/promotion-service.md`](cards/promotion-service.md) — Criteria evaluation, atomic promotion + twin spawn, demotion (Plan 7 ✓)
- [`cards/drift-monitor.md`](cards/drift-monitor.md) — Live-vs-paper-twin drift metrics + system-wide kill switch (Plan 7 ✓)
- [`cards/e2e-suite.md`](cards/e2e-suite.md) — Playwright e2e tests (local, Chromium, real backend + test DB)
- [`cards/frontend-shell.md`](cards/frontend-shell.md) — Layout, routing, theme, API base, React Query (Plan 8 ✓)
- [`cards/dashboard.md`](cards/dashboard.md) — /dashboard/summary aggregator + home-page widgets (Plan 9 ✓)
- [`cards/strategies-page.md`](cards/strategies-page.md) — /strategies registry + 6-tab detail + halt/unhalt (Plan 10 ✓)
- [`cards/promotion-center.md`](cards/promotion-center.md) — Promotion Center daily-driver UI (Plan 11 ✓)
- [`cards/backtests-page.md`](cards/backtests-page.md) — Backtests history + detail + comparison + run form (Plan 12 ✓)
- [`cards/cash-ledger.md`](cards/cash-ledger.md) — per-strategy cash mutation, reconciliation, lifecycle
- [`cards/system-pages.md`](cards/system-pages.md) — Universe, Markets, Settings read-only pages (Plan 13 ✓)
- [`cards/realtime-bus.md`](cards/realtime-bus.md) — Postgres LISTEN/NOTIFY SSE bus; event taxonomy, publishers, keepalive semantics, TopBar chips (Plan 18 ✓)
- [`cards/market-universe.md`](cards/market-universe.md) — Editable per-market ticker list; add/remove with broker probe + audit log; pre-trade subset gate (editable-universe ✓)
- [`cards/news-layer.md`](cards/news-layer.md) — defensive news halt (Alpaca News poll → ticker-overlap → auto-halt)

## Foundation Status (Plan 1)

What's done after Plan 1 ships:
- 7-pillar package layout (some pillars empty, ready for fill-in)
- Postgres schema (13 tables) via Alembic
- SQLAlchemy models for all tables
- Pydantic schemas for value objects (Market, Signal taxonomy, Order, Fill, Position)
- FastAPI app with `/health` endpoint
- US market seed
- docker-compose dev environment
- Test scaffolding (unit + integration tiers)

## Plan 2 Status — Broker + Market-Data Ingest

What's done after Plan 2 ships:
- `BaseBroker` Protocol + broker-shaped DTOs (HistoricalBar, BrokerOrderStatus, BrokerFill, BrokerPosition, BrokerAccount)
- `AlpacaBroker` — concrete trading-side impl (orders / cancels / fills / account / positions / clock)
- `AlpacaDataClient` — historical OHLCV with pagination + NYC date normalization
- Shared `AlpacaHTTP` plumbing (auth, retries on 429/5xx, asyncio semaphore)
- Broker exception hierarchy (`BrokerError` + 5 subclasses; retriable vs terminal)
- `market_data_service.ingest_market_data` — idempotent upsert into `market_data_daily`
- CLI script (`scripts/ingest_market_data.py`) + `make ingest`
- Cards: `cards/broker-alpaca.md`, `cards/market-data-ingest.md`

What's NOT done in Plan 2 (deferred):
- Any strategy (Plan 3)
- Any backtest (Plan 4)
- Any execution engine wiring (Plan 5) — the broker's `submit_order` is defined but has no caller
- Any scheduling (Plan 6) — ingest is operator-driven via `make ingest`
- Corporate actions / FX rates (Plan 6+)
- Any promotion (Plan 7)
- Any UI (Plan 8+)

## Plan 3 Status — Strategy Framework

What's done after Plan 3 ships:
- `BaseStrategy` ABC + `Cadence` (StrEnum) + `RiskConfig` + `PromotionCriteria` (frozen Pydantic models)
- Registry (`@register_strategy`, `get_strategy`, `list_strategies`) + auto-discovery walk on `tradingtool.strategies` import
- `_lib/momentum.py` — total return + ranking primitives (DRY base for future momentum strategies)
- `dual_momentum_weekly` reference strategy (signal correctness verified against known fixtures)
- `services/strategy_onboarding.py` — upsert strategies-table rows for discovered classes; idempotent; operator-controlled fields preserved on re-run
- CLI script (`scripts/onboard_strategies.py`) + `make onboard-strategies`
- Card: `cards/strategy-framework.md`

What's NOT done in Plan 3 (deferred):
- Antonacci equity-curve regression test → Plan 4 (needs backtest engine)
- Backtest engine itself → Plan 4
- Execution-engine wiring (signal → order) → Plan 5
- Scheduler / cadence-driven invocation → Plan 6
- Strategy listing endpoint / promotion UI → Plan 9

## Plan 4 Status — Backtest Engine

What's done after Plan 4 ships:
- `services/backtest/` package: `result.py` (BacktestResult + EquityPoint + Trade + BacktestSummary), `data_source.py` (MarketDataSource Protocol + In-Memory + DB), `fills.py` (simulate_fills), `metrics.py` (Sharpe / Sortino / Calmar / max DD / etc.), `engine.py` (run_backtest loop), `persistence.py` (save_backtest_result)
- CLI script (`scripts/run_backtest.py`) + `make backtest`
- End-to-end integration test on synthetic bars for `dual_momentum_weekly`
- Card: `cards/backtest-engine.md`

What's NOT done in Plan 4 (deferred):
- Antonacci literature regression test → needs real-history fixture (Plan 6's scheduler-ingested bars or a one-shot CSV) + the published numbers
- Risk-cap-aware signals_to_orders shared with live execution → Plan 5
- Multi-strategy / portfolio backtests → not in v1 scope

## Plan 5 Status — Execution Engine

What's done after Plan 5 ships:
- `services/execution_engine.py`: `signals_to_orders` (pure, shared with backtest) + `submit_orders` (async, broker-submission + retries + persistence) + `execute_strategy_tick` orchestrator + persistence helpers
- `services/risk_service.py`: `apply_risk_caps` enforcing `max_position_pct`, `max_gross_exposure`, cash sufficiency
- Pre-trade gates: strategy halt + LIVE_TRADING_ENABLED + SYSTEM_MAX_LIVE_STRATEGIES + market-open
- Backtest engine refactored to use shared `signals_to_orders` (restores spec's signal-alignment guarantee at the orders layer)
- CLI script (`scripts/run_strategy_tick.py`) + `make run-tick`
- Card: `cards/execution-engine.md`

What's NOT done in Plan 5 (deferred):
- Scheduler / cadence-driven invocation → Plan 6 (today: `make run-tick STRATEGY=... ASOF=...` is operator-driven)
- `poll_open_orders` job (broker → fills → positions reconciliation) → Plan 6
- EOD snapshot + automatic halts on daily-loss-cap → Plan 6
- Sector-cap enforcement → deferred until sector metadata is ingested
- Promotion / paper→live mode flip → Plan 7
- Drift monitor → Plan 7

## Plan 6 Status — Scheduler + EOD Snapshots

What's done after Plan 6 ships:
- APScheduler v3 wiring (`AsyncIOScheduler` + `AsyncIOExecutor` + `MemoryJobStore`)
- Calendar helpers via `pandas-market-calendars`
- 4 job types: `tick_<strategy>`, `ingest_<market>`, `eod_<market>`, `poll_open_orders`
- Fill reconciliation (broker → `fills` + `positions` + `orders.status`)
- EOD snapshot job (writes `daily_snapshots`, auto-halts on `RiskConfig.max_daily_loss_pct`)
- Job registry with idempotent registration (remove_all + re-add)
- CLI: `scripts/start_scheduler.py` + `make scheduler-start`
- Card: `cards/scheduler.md`

What's NOT done in Plan 6 (deferred):
- `refresh_promotion_status` job → Plan 7
- `drift_check` job → Plan 7
- `pre_open_health_check` job → Plan 7
- Live trading mode in `poll_open_orders.ACTIVE_MODES` → Plan 7
- `SYSTEM_MAX_LIVE_DRAWDOWN` system-wide kill switch → Plan 7
- Corporate-actions ingest → not in v1 scope
- PostgresJobStore → not needed until pause-while-running matters
- FastAPI lifespan integration → Plan 8
- `broker_fill_id` dedup column migration

## Plan 7 Status — Promotion + Drift + System Kill Switch

What's done after Plan 7 ships:
- `services/promotion_service.py` — `evaluate_promotion_criteria` (5 criteria) + `promote_strategy` (atomic INSERT log + UPDATE mode + INSERT twin row) + `demote_strategy`; `PromotionError` / `PromotionCriteriaNotMet`
- `strategies.resolve_strategy_class` — strips `_paper_twin` suffix so the twin shares the live strategy's class
- `services/drift_monitor.py` — `compute_drift` returns `DriftReport` (signal_match_pct + max_fill_price_diff_bps + pnl_gap_pct) over 30-day window
- `services/scheduler/jobs/drift.py` — `drift_check_job` registered at 22:15 UTC; halts live on `signal_match < 1.0` or `abs(pnl_gap) > 5%`
- `services/system_kill_switch.py` — aggregate-live-drawdown enforcement; EOD snapshot calls `_check_system_kill_switch` which engages the flag + halts all live strategies on breach
- Pre-trade gate consults `is_live_kill_engaged` when mode='live' and refuses with `GATE_SYSTEM_LIVE_KILL`
- `poll_open_orders` now derives active modes from the strategies table (no more hard-coded `ACTIVE_MODES`)
- CLIs: `scripts/promote_strategy.py`, `scripts/demote_strategy.py` + `make promote` / `make demote`
- Cards: `cards/promotion-service.md`, `cards/drift-monitor.md`

What's NOT done in Plan 7 (deferred):
- Promotion / drift UI → Plan 9
- `refresh_promotion_status` job (cadence-driven evaluation surfacing) → Plan 8+
- `pre_open_health_check` job → not yet scheduled
- Per-strategy drift thresholds (currently global constants in `drift.py`) → minor follow-up
- Auto-close-on-demote (today the operator decides) → product call deferred → minor future task

## Plan 8 Status — Frontend Foundation

What's done after Plan 8 ships:
- `frontend/` Vite + React 19 + TypeScript scaffold (strict TS, `noUncheckedIndexedAccess`)
- Tailwind 3 + dark theme via CSS variables on `:root`
- react-router-dom v7 shell with the 8 spec routes wrapped in `AppLayout`
- `Sidebar` (lucide icons) + `TopBar` (mounts `HealthPill`)
- UI primitives: `Card`, `Badge`, `Button`
- API base (`apiFetch` + `ApiError`) + React Query (`QueryClient`, 30s staleTime)
- `/health` wired end-to-end: `fetchHealth` → `useHealth` → `HealthPill` → `Dashboard` card
- Vitest scaffolding (jsdom + Testing Library) + 9 component/api tests
- ESLint flat config (typescript-eslint + react-hooks + react-refresh)
- Backend: CORS middleware allowing `FRONTEND_ORIGIN` (defaults to `http://localhost:5193`)
- docker-compose `frontend` service + `make frontend-*` targets
- Cards: `cards/frontend-shell.md`; new `docs/frontend-files.md`

What's NOT done in Plan 8 (deferred):
- Dashboard widgets (equity curve, today's P&L, live strategy cards) → Plan 9
- Strategies / StrategyDetail tables + tabs → Plan 10
- Promotion Center daily-driver UI → Plan 11
- Backtests, Universe, Markets, Settings pages → Plans 12+
- Playwright promotion-flow suite → with Plan 11
- Light-theme toggle → minor follow-up (CSS-variable structure is ready)

## Plan 9 Status — Dashboard

What's done after Plan 9 ships:
- Backend: `schemas/dashboard.py` (5 frozen Pydantic), `services/dashboard_service.py` (3 pure aggregators + DB-backed orchestrator), `api/dashboard.py` (`GET /dashboard/summary`)
- Frontend: `pages/Dashboard.tsx` composes `MetricsTiles` + `EquityCurve` (recharts) + `StrategyCardGrid` + `AlertsList`; React Query hook polls every 60s
- `lib/format.ts` — single source of money/pct formatting for v1
- Card: `cards/dashboard.md`
- One bonus fix: anchored the root `.gitignore` `/lib/` rule (was unintentionally swallowing `frontend/src/lib/`)

What's NOT done in Plan 9 (deferred):
- FX conversion to `REPORTING_CURRENCY` (`fx_rates_daily` is empty in v1)
- Per-strategy sparklines
- Custom date-range selectors

## Plan 10 Status — Strategies + Strategy Detail

What's done after Plan 10 ships:
- Backend: `schemas/strategies.py` (10 frozen Pydantic) + `services/strategies_service.py` (3 pure helpers + 4 DB reads + halt/unhalt actions) + `api/strategies.py` (8 routes)
- Frontend: `pages/Strategies.tsx` (registry + filters), `pages/StrategyDetail.tsx` (header with HaltButton + 5 tabs); 6 read hooks + 2 mutation hooks; generic `Tabs` primitive
- Card: `cards/strategies-page.md`
- Test growth: +7 backend unit + 10 backend integration; +7 frontend (Tabs 2 + StrategiesTable 2 + HaltButton 2 + CriteriaTab 1)

What's NOT done in Plan 10 (deferred):
- Backtests tab → Plan 12 (Backtests page will own this)
- Promotion-from-detail-page button → Plan 11 (Promotion Center is the canonical surface)
- "Next tick" column → scheduler-aware computation deferred
- Sortable columns → minor follow-up
- Per-row inline halt button → minor follow-up

## Plan 11 Status — Promotion Center

What's done after Plan 11 ships:
- Backend: `schemas/promotion.py` (3 frozen Pydantic), `services/promotion_view_service.py` (list_candidates + log), `api/promotion.py` (3 routes; reuses Plan 7 promote_strategy)
- Frontend: `pages/PromotionCenter.tsx`, `CandidateCard`, `PromoteModal`, `PromotionLog`; new generic `Modal` primitive
- Tests: +4 backend integration, +5 frontend (Modal 3 + CandidateCard 2)
- Card: `cards/promotion-center.md`

What's NOT done in Plan 11 (deferred):
- Playwright end-to-end suite (spec section 17) → future
- Force-override toggle in the modal — always sends `force: false` for now
- Reason text inline (currently behind a toggle)

## Plan 12 Status — Backtests Page

What's done after Plan 12 ships:
- Backend: `schemas/backtests.py`, `api/backtests.py` (GET list + GET detail + POST run); reuses Plan 4 `run_backtest` and `save_backtest_result`
- Frontend: `pages/Backtests.tsx`, `BacktestsTable`, `BacktestDetailModal` (recharts curve + summary + trades), `RunBacktestForm`, `ComparisonOverlay` (multi-run LineChart)
- Tests: +5 backend integration

What's NOT done in Plan 12 (deferred):
- Async / job-queue execution — POST /backtests runs synchronously on the request thread (OK for v1)
- Strategy selector dropdown in the run form (currently free-text)
- By-year breakdown chart in the detail modal

## Plan 13 Status — Universe + Markets + Settings (v1 complete)

What's done after Plan 13 ships:
- Backend: `schemas/system.py`, `api/system.py` (GET /universe/{code}, /markets, /settings)
- Frontend: `pages/Universe.tsx` (tabs per market), `pages/Markets.tsx` (registry table), `pages/Settings.tsx` (read-only env inspector with masked secrets)
- Tests: +4 backend integration
- Card: `cards/system-pages.md`

**This completes the spec's 8-page UI surface.** All routes are real; the front-end no longer ships any `_PagePlaceholder` stubs.

What's NOT done in Plan 13 (deferred to future v1.x):
- Editable Universe (today: derived from `market_data_daily`)
- Settings write path (LIVE_TRADING_ENABLED toggle) — landed in Plan 17
- Live broker reachability probe on /markets — done in Plan 15 (`?probe=true`)
- FX rate display on /markets once fx_rates_daily ingest exists — done in Plan 16

## Plans 14–16 Status — Deferred-work burndown

**Plan 14 — polish pack (frontend + small backend):**
- Sortable Strategies columns + per-row inline halt/unhalt button
- By-year breakdown BarChart in BacktestDetailModal; Strategy dropdown in RunBacktestForm
- Force-override toggle in PromoteModal + reason text inline in CandidateCard
- Light/dark theme toggle wired via CSS variables (`ThemeToggle` in TopBar)
- Sparkline per strategy card on Dashboard (backend `StrategyCard.sparkline`)
- Date-range selector on Dashboard (7d / 30d / 90d / 1y) — backend `?days=` param
- Per-strategy `DriftThresholds` on `BaseStrategy` (drift_check_job consults it; safe fallback)
- `demote_strategy(close_positions=True)` zeros open live positions before flipping mode (CLI: `--close-positions`)

**Plan 15 — scheduler infra:**
- Migration 0002: `fills.broker_fill_id` + unique partial index. Poll job dedups authoritatively on broker_fill_id (fallback: `(order_id, filled_at)`)
- New cadence jobs: `refresh_promotion_status` (daily 22:30 UTC), `pre_open_health_check` (Mon-Fri 13:00 UTC — engages system live kill switch on probe failure when live trading is enabled)
- FastAPI lifespan integration: `ENABLE_SCHEDULER_LIFESPAN=true` starts APScheduler with the app; default false (kept the canonical `make scheduler-start` path)
- `GET /markets?probe=true` runs best-effort reachability per distinct broker binding; UI gets a Probe Brokers button + reachability badge

**Plan 16 — FX ingest + conversion:**
- New: `clients/fx/frankfurter.py`, `services/fx_service.py` (`ingest_fx_rates`, `get_fx_rate`, `convert_to`), `services/scheduler/jobs/fx_ingest.py` (daily 17:00 UTC), `scripts/ingest_fx_rates.py` + `make ingest-fx`
- `GET /markets` surfaces `fx_rate_to_reporting` per market; UI shows a new FX column
- Card: `cards/fx-ingest.md`

Test totals at end of Plan 16: **200 unit + 103 integration** backend, **33 vitest** frontend. Scheduler boots **8 jobs** (was 5 at end of Plan 13).

Explicitly **not** tackled (v2 territory, documented per-card):
- Playwright end-to-end suite — adds an entire test tier
- Corporate-actions ingest — needs a new data source
- PostgresJobStore — spec explicitly defers until pause-while-running matters
- Antonacci literature regression test — needs published numbers to assert against
- Per-strategy cash ledger — cross-cutting refactor (positions/execution/backtest); kept as `capital - cost_basis` approximation
- Editable universe — **implemented** (see [`cards/market-universe.md`](cards/market-universe.md))
- Async backtest queue — `POST /backtests` runs synchronously (sufficient for reference strategy timings)

## Plan 17 — Settings Write Path

What's done after Plan 17 ships:
- Migration 0003: `system_settings_history.reason TEXT NOT NULL`
- `services/runtime_settings_service.py` — `get_live_trading_enabled`, `get_max_live_strategies`, `get_effective_source`, `get_row_metadata`, `set_setting` (atomic UPSERT + history INSERT, length/type validation, structured audit log); env-cached fallback for `session=None` callers
- `GET /settings` shape: per-row `writable` + `effective_source` (`db`/`env`/`default`) + `updated_by` + `updated_at`
- `POST /settings/{key}`: allowlist-gated; 400 `not_writable` / 422 type/length semantics; optional `cap_down_warning` in 200 body
- `GET /settings/history`: paginated audit log (default 50, clamped 200, most-recent-first)
- Pre-trade gate + pre-open health + /health route through the runtime-settings-service when a session is available; env-cached fallback preserved for legacy callers
- Frontend: `SettingsReadOnlyTable` + `AcknowledgeModal` + `WritableSettingForm` + `SettingsHistoryCard` coordinated by `Settings.tsx`
- `Modal` primitive gained `dismissable={false}`; `Button` primitive gained `warning` variant
- v1 trust note: `changed_by` is caller-supplied and untrusted, matching the `PromoteRequest.by` pattern — no auth layer

Test totals at end of Plan 17: **225 unit + 135 integration** backend, **48 vitest** frontend.

## Plan 18 — Realtime UI (SSE)

What's done after Plan 18 ships:
- `services/realtime_bus.py` — `publish()` + `listen_loop()` over postgres LISTEN/NOTIFY
- `api/events.py` — `GET /events` SSE endpoint with 15s keepalive (uses FIRST_COMPLETED with a persistent anext task so keepalives don't close the asyncpg connection)
- 5 publisher sites wired: runtime_settings_service, system_kill_switch, scheduler/jobs/snapshot, scheduler/jobs/poll, scheduler/jobs/drift
- `frontend/src/api/realtime.tsx` — RealtimeProvider + useRealtimeStatus hook
- TopBar shows green `· STREAM` chip when SSE is open (distinct from HealthPill's `· LIVE` trading-mode chip)
- Pages are SSE-unaware; events drive React Query key invalidation
- Settings flips reflect across tabs in ~1 s (cross-tab smoke verified)

Test totals at end of Plan 18: **229 unit + 146 integration** backend, **56 vitest** frontend.

Card: [`cards/realtime-bus.md`](cards/realtime-bus.md)

## Plan 19 — Per-Ticker News Quarantine

What's done after Plan 19 ships:
- `ticker_quarantines` table (migration 0007) + service + sweep job
- `signals_to_orders` gains required `quarantined_tickers` kwarg; gate drops buys, allows sells
- `news_action_service` rewritten: per-(strategy, ticker) UPSERT instead of strategy-halt
- SSE: `ticker_quarantine_changed` (deprecates `news_action_taken`)
- Frontend: `QuarantinesTable` + new `ticker_quarantined` alert kind + realtime hook
- Rollout: migration backfills 24h-window halts; `scripts/unhalt_news_halted_strategies.py` flips affected strategies back to enabled

Card: [`cards/news-layer.md`](cards/news-layer.md)
