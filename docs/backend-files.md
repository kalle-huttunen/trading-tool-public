# Backend Files

One line per file. Updated as plans land.

## src/tradingtool/

- `__init__.py` — package marker
- `main.py` — FastAPI app entrypoint; mounts /health
- `settings.py` — pydantic-settings; loads .env; safety defaults (live trading off); lazy `get_settings()`
- `db.py` — async SQLAlchemy engine + session factory (lazy bind)

## src/tradingtool/api/

- `__init__.py` — package marker
- `health.py` — GET /health (status + live-trading flag + DB reachability)
- `dashboard.py` — GET /dashboard/summary (single-shot aggregator for the home page)
- `strategies.py` — GET /strategies, /strategies/{name}, /equity, /positions, /activity, /criteria + POST /halt, /unhalt
- `events.py` — GET /events SSE endpoint with 15s keepalive (Plan 18)

## src/tradingtool/clients/

- `__init__.py` — re-exports `BrokerError` + 5 subclasses (single import point for callers handling broker failures)
- `exceptions.py` — `BrokerError` hierarchy (`AuthError`, `RateLimitError`, `BrokerUnavailable`, `OrderRejected`, `MarketDataNotFound`)
- `_alpaca_http.py` — shared httpx wrapper used by both Alpaca clients: auth headers, asyncio semaphore (bounded concurrency), tenacity retries on 429 + 5xx
- `brokers/__init__.py` — re-exports `BaseBroker` Protocol + DTOs + `AlpacaBroker`
- `brokers/base.py` — `BaseBroker` Protocol; broker-shaped DTOs (`HistoricalBar`, `BrokerAccount`, `BrokerOrderStatus`, `BrokerFill`, `BrokerPosition`)
- `brokers/alpaca.py` — `AlpacaBroker` (trading API v2 + data delegation); Alpaca→our status mapping
- `market_data/__init__.py` — re-exports `AlpacaDataClient`
- `market_data/alpaca_data.py` — daily OHLCV (`/v2/stocks/bars`) with pagination + NYC trading-session date normalization

## src/tradingtool/strategies/

- `__init__.py` — registry (`@register_strategy`, `get_strategy`, `list_strategies`) + auto-discovery walk on import
- `base.py` — `BaseStrategy` ABC + `Cadence` (StrEnum) + `RiskConfig` + `PromotionCriteria` + `UniverseFn` alias
- `_lib/__init__.py` — re-export of momentum primitives
- `_lib/momentum.py` — `total_return_over`, `total_returns_per_ticker`, `rank_descending`
- `dual_momentum_weekly.py` — Antonacci-style reference strategy (universe of 8 ETFs; weekly Friday close)

## src/tradingtool/services/

- `__init__.py` — re-exports `ingest_market_data` + `ensure_strategy_rows` (Plans 4–7 add execution, backtest, scheduler, promotion, drift, snapshot, risk)
- `market_data_service.py` — `ingest_market_data` orchestrator: pulls bars from any `BaseBroker`, upserts via Postgres `ON CONFLICT DO UPDATE` on `(market_code, ticker, asof)`
- `strategy_onboarding.py` — `ensure_strategy_rows` upserts a row per discovered strategy; preserves operator-controlled fields on replay
- `backtest/__init__.py` — re-exports `run_backtest`, `save_backtest_result`, value objects, data sources
- `backtest/result.py` — `BacktestResult` + `EquityPoint` + `Trade` + `BacktestSummary` (frozen Pydantic)
- `backtest/data_source.py` — `MarketDataSource` Protocol + `InMemoryMarketDataSource` (tests) + `DBMarketDataSource` (reads `market_data_daily`)
- `backtest/fills.py` — `simulate_fills` (next-day open + slippage + commission)
- `backtest/metrics.py` — Sharpe / Sortino / Calmar / max DD / win rate / exposure / turnover
- `backtest/engine.py` — `run_backtest` main loop
- `backtest/persistence.py` — `save_backtest_result` → `backtest_runs`
- `execution_engine.py` — `signals_to_orders` (pure) + `submit_orders` (async) + `execute_strategy_tick` orchestrator + persistence helpers
- `risk_service.py` — `apply_risk_caps` (per-strategy position / gross-exposure / cash checks)
- `scheduler/__init__.py` — public surface: `make_scheduler`, `register_all_jobs`
- `scheduler/calendars.py` — `trading_days`, `is_trading_day`, `next_close_time`, `next_open_time` (pandas-market-calendars wrapper)
- `scheduler/runner.py` — `make_scheduler` factory (AsyncIOScheduler + MemoryJobStore + misfire policy)
- `scheduler/registry.py` — `register_all_jobs` walks strategies + markets, wires triggers
- `scheduler/jobs/tick.py` — `tick_strategy_job` wraps `execute_strategy_tick`
- `scheduler/jobs/ingest.py` — `ingest_market_data_job` + `universe_for_market`
- `scheduler/jobs/poll.py` — `poll_open_orders_job` + `resolve_active_modes` (queries strategies table for active modes)
- `scheduler/jobs/snapshot.py` — `eod_snapshot_job` (`daily_snapshots` + auto-halt + system-wide kill switch trigger)
- `scheduler/jobs/drift.py` — `drift_check_job` (per-live-strategy drift compare + auto-halt)
- `promotion_service.py` — `evaluate_promotion_criteria` + `promote_strategy` (atomic flip + twin spawn) + `demote_strategy`; `PromotionError` / `PromotionCriteriaNotMet`
- `drift_monitor.py` — `compute_drift` returning `DriftReport` (signal_match_pct + max_fill_price_diff_bps + pnl_gap_pct over 30-day window)
- `system_kill_switch.py` — `aggregate_live_equity_by_asof`, `compute_aggregate_live_drawdown`, `is_live_kill_engaged`, `engage_live_kill_switch`
- `dashboard_service.py` — `compute_totals`, `max_drawdown_from_curve`, `build_strategy_cards` (pure) + `build_equity_curve`, `build_alerts`, `get_dashboard_summary` (DB-backed)
- `strategies_service.py` — `list_strategies`, `get_strategy_detail`, `get_strategy_equity/positions/activity/criteria`, `halt_strategy`, `unhalt_strategy`, `merge_activity` (pure), `_sharpe_from_pnl_series` + `_max_dd_from_equity`
- `runtime_settings_service.py` — runtime-settable system settings (readers, writer, get_row_metadata) with env fallback
- `market_universe_service.py` — read + add/remove + seed surface for the per-market ticker list
- `realtime_bus.py` — postgres LISTEN/NOTIFY pub/sub for SSE realtime UI; publish() + listen_loop() + ALLOWED_EVENT_TYPES (Plan 18)

## src/tradingtool/models/

- `__init__.py` — re-exports every model so `from tradingtool.models import *` registers them on Base.metadata
- `base.py` — DeclarativeBase
- `market.py` — Market (PK code)
- `market_universe.py` — MarketUniverse + MarketUniverseHistory ORM models
- `strategy.py` — Strategy (PK name; CHECK constraints on mode/status)
- `strategy_promotion_log.py` — StrategyPromotionLog (audit row per paper↔live flip)
- `signal.py` — Signal (intent emitted by a strategy)
- `order.py` — Order (instruction sent to a broker; CHECK constraints on side/type/status)
- `fill.py` — Fill (execution event from a broker; FK order_id)
- `position.py` — Position (current state; composite PK)
- `daily_snapshot.py` — DailySnapshot (EOD per strategy/market/mode; composite PK)
- `market_data.py` — MarketDataDaily (OHLCV; composite PK market/ticker/asof)
- `fx_rate.py` — FxRateDaily (cross-currency for portfolio rollups)
- `backtest_run.py` — BacktestRun (saved equity curve + summary)
- `system_settings.py` — SystemSetting + SystemSettingHistory (operator-controlled config)

## alembic/versions/

- `0003_settings_history_reason.py` — adds reason TEXT NOT NULL to system_settings_history
- `0004_market_universe.py` — tables + indexes (schema only; seed is in onboard_strategies)

## src/tradingtool/schemas/

- `__init__.py` — re-exports all value objects
- `market.py` — Market (frozen)
- `signal.py` — TargetWeight | TargetShares | Exit (the Signal taxonomy)
- `order.py` — Order + side/type/status literals
- `fill.py` — Fill
- `position.py` — Position
- `dashboard.py` — DashboardSummary + DashboardTotals + StrategyCard + DashboardAlert + DashboardEquityPoint
- `strategies.py` — StrategyListItem + StrategyDetail + StrategyEquityOverlay/Row + StrategyPositionRow + StrategyActivityItem + StrategyCriterionResult/CriteriaResponse + Halt/UnhaltStrategyRequest

## scripts/

- `__init__.py` — package marker (so pytest can import `scripts.seed_markets`)
- `seed_markets.py` — idempotent seed of reference markets (US in Plan 1)
- `ingest_market_data.py` — CLI wrapper around `ingest_market_data` (Plan 2)
- `onboard_strategies.py` — CLI wrapper around `ensure_strategy_rows` (Plan 3)
- `run_backtest.py` — CLI wrapper around `run_backtest` + `save_backtest_result` (Plan 4)
- `run_strategy_tick.py` — CLI wrapper around `execute_strategy_tick` (Plan 5)
- `start_scheduler.py` — long-running scheduler process (Plan 6)
- `promote_strategy.py` — CLI wrapper around `promote_strategy` (Plan 7)
- `demote_strategy.py` — CLI wrapper around `demote_strategy` (Plan 7)

## tests/

- `unit/conftest.py` — autouse env isolation (unit tier only)
- `unit/test_settings.py` — Settings env loading + safety defaults + singleton
- `unit/test_schemas.py` — value-object validation (signal taxonomy + order constraints)
- `unit/test_client_exceptions.py` — broker exception hierarchy (retriable vs terminal branches)
- `unit/test_broker_protocol.py` — `BaseBroker` Protocol shape (catches signature drift)
- `unit/test_alpaca_http.py` — auth + retries + semaphore + status mapping
- `unit/test_alpaca_data.py` — bars parsing + pagination + NYC date normalization
- `unit/test_alpaca_broker.py` — Alpaca trading endpoints (orders / cancels / fills / account / positions)
- `integration/conftest.py` — async engine + per-test transaction-rolled-back session
- `integration/test_migrations.py` — all 13 tables present + one CHECK constraint round-trip
- `integration/test_models.py` — every key model can be inserted and PK-fetched
- `integration/test_health_endpoint.py` — /health returns 200 + live_trading=false
- `integration/test_seed_markets.py` — US row created + idempotent re-run
- `integration/test_market_data_ingest.py` — round-trip upsert + idempotency on replay
- `unit/test_strategy_base.py` — `Cadence` / `RiskConfig` / `PromotionCriteria` value objects + `BaseStrategy` ABC enforcement
- `unit/test_strategy_registry.py` — register / lookup / duplicate / auto-discovery walk
- `unit/test_lib_momentum.py` — total return + ranking primitives
- `unit/test_dual_momentum_weekly.py` — known-fixture signal correctness
- `integration/test_strategy_onboarding.py` — DB upsert + replay idempotency + operator-field preservation
- `unit/test_backtest_result.py` — BacktestResult value-object validation + JSON round-trip
- `unit/test_backtest_data_source_in_memory.py` — InMemoryMarketDataSource protocol behavior
- `unit/test_backtest_fills.py` — fill simulation correctness
- `unit/test_backtest_metrics.py` — metric formulas on known curves
- `unit/test_backtest_engine_loop.py` — engine plumbing on deterministic fixtures
- `integration/test_backtest_data_source_db.py` — DBMarketDataSource against market_data_daily
- `integration/test_backtest_persistence.py` — BacktestResult ↔ backtest_runs round-trip
- `integration/test_backtest_end_to_end.py` — full run of dual_momentum_weekly on synthetic bars
- `unit/test_risk_service.py` — risk-cap enforcement
- `unit/test_signals_to_orders.py` — diff math + signal-type handling
- `unit/test_pre_trade_checks.py` — gate matrix
- `unit/test_submit_orders.py` — broker submission + retry / failure paths
- `integration/test_execution_persistence.py` — signals + orders DB round-trips
- `integration/test_execute_strategy_tick.py` — end-to-end with mocked broker + DB
- `unit/test_scheduler_calendars.py` — calendar helpers
- `unit/test_scheduler_runner.py` — scheduler factory
- `integration/test_scheduler_tick_job.py` — tick wrapper end-to-end
- `integration/test_scheduler_ingest_job.py` — ingest wrapper + universe union
- `integration/test_scheduler_poll_job.py` — fill reconciliation
- `integration/test_scheduler_snapshot_job.py` — daily_snapshots + auto-halt
- `integration/test_scheduler_registry.py` — register_all_jobs idempotency
- `unit/test_strategy_class_resolver.py` — twin-name suffix resolution
- `unit/test_promotion_criteria.py` — per-criterion evaluator math
- `unit/test_system_kill_switch.py` — aggregate-drawdown math
- `integration/test_promotion_service.py` — atomic promote + twin spawn + force path
- `integration/test_demotion_service.py` — live → paper + state-guard refusals
- `integration/test_poll_live_mode.py` — `resolve_active_modes` reflects DB rows
- `integration/test_tick_paper_twin.py` — twin shares live's class via resolver + persists as twin
- `integration/test_drift_monitor.py` — signal/fill/pnl-gap metrics over a 30-day window
- `integration/test_drift_check_job.py` — auto-halt on threshold breach
- `integration/test_pre_trade_live_kill.py` — gate consults `live_kill_engaged` for live orders only
- `unit/test_dashboard_service.py` — pure aggregator math (totals + drawdown + strategy cards)
- `integration/test_dashboard_endpoint.py` — /dashboard/summary end-to-end with seeded DB
- `unit/test_strategies_service.py` — merge_activity + sharpe + max DD pure helpers
- `integration/test_strategies_endpoints.py` — list / detail / equity / positions / activity read endpoints
- `integration/test_strategy_halt_unhalt.py` — halt/unhalt roundtrip + 409s + 404s
- `unit/test_runtime_settings_service.py` — unit tests for service pure helpers and readers
- `unit/test_realtime_bus.py` — publish() payload format + allowlist enforcement (Plan 18)
- `integration/test_runtime_settings_service.py` — DB-backed tests for the write path
- `integration/test_settings_write_api.py` — integration tests for POST/GET endpoints + history
- `integration/test_settings_runtime_gates.py` — seam tests showing DB writes reach the pre-trade gate and /health without restart
- `integration/test_realtime_bus.py` — publish/listen roundtrip + transactional NOTIFY guarantee (Plan 18)
- `integration/test_events_endpoint.py` — SSE happy path + keepalive regression + multi-subscriber + disconnect cleanup (Plan 18)
- `integration/test_realtime_publishers.py` — per-call-site event-firing assertions; each test cleans its committed rows (Plan 18)
