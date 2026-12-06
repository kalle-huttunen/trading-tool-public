# Card: Scheduler

**Pillar:** Brain (`src/tradingtool/services/scheduler/`)
**Status:** Implemented in Plan 6
**Spec:** Section 13 (Scheduler & Job Catalog), Section 14.3 (Halt — auto-halt on daily-loss-cap)

## 1. Purpose

Wire APScheduler so strategies tick on their cadence without manual intervention. Four job types ship in v1:

| Job | Trigger | What it does |
|---|---|---|
| `tick_<strategy>` | Cadence + market calendar | Calls `execute_strategy_tick` for one strategy |
| `ingest_<market>` | 30 min after market close | Pulls daily OHLCV for the tickers in `market_universe[market]` |
| `eod_<market>` | 60 min after market close | Writes `daily_snapshots` rows + auto-halts on daily-loss-cap |
| `poll_open_orders` | Every 30s | Reconciles broker fills → `fills` + `positions` + `orders.status` |
| `news_ingest` | Every 60s | Polls Alpaca News, dedups, applies halt policy, publishes SSE |

## 2. Public surface

```python
from tradingtool.services import make_scheduler, register_all_jobs

settings = get_settings()
scheduler = make_scheduler(settings=settings)
async with get_session() as session:
    await register_all_jobs(scheduler=scheduler, session=session, settings=settings)
    await session.commit()
scheduler.start()
# ... run forever ...
scheduler.shutdown(wait=True)
```

CLI: `make scheduler-start` (detached). Stop by restarting the app container.

## 3. Architecture

- **AsyncIOScheduler + AsyncIOExecutor + MemoryJobStore** — APScheduler v3.
- **Idempotent registration** — `register_all_jobs` clears all jobs first, then walks `list_strategies()` + `markets` and adds deterministic IDs.
- **MemoryJobStore (not Postgres)** — halt is via `strategies.status='halted'` (checked inside `execute_strategy_tick`), not via scheduler pause. Restart re-registers the same jobs.

## 4. Missed-tick policy (spec sec 13)

| Setting | Value | Effect |
|---|---|---|
| `misfire_grace_time` | 300 (sec) | A tick fires up to 5 min late, then drops |
| `coalesce` | True | Multiple queued firings collapse into one |
| `max_instances` | 1 | Never two ticks of the same job overlap |

## 5. Cadence → trigger mapping

| Cadence | Trigger |
|---|---|
| `DAILY_AFTER_CLOSE` | Cron: Mon-Fri at `market_close + 1min` UTC |
| `WEEKLY_FRIDAY_CLOSE` | Cron: Fri at `market_close + 1min` UTC |
| `MONTHLY_FIRST_BDAY` | Cron: day 1-7, Monday, at `market_close + 1min` UTC |
| `INTRADAY_15MIN` | Raises `NotImplementedError` |

## 6. Fill reconciliation (poll_open_orders)

Every 30s, for each active mode (paper; live arrives with Plan 7):

1. `since = MAX(filled_at) FROM fills JOIN orders WHERE mode=?` (or `now() - 24h`)
2. `broker_fills = await broker.get_fills_since(since)`
3. For each fill: resolve internal order_id, dedup by `(order_id, filled_at)`, INSERT fill, UPDATE positions, UPDATE order status

## 7. EOD snapshot + auto-halt

Per market, 60 min after close:

1. Mark positions to market using `market_data_daily.close` for today
2. Compute `equity = capital - cost_basis + mark_to_market`
3. UPSERT `daily_snapshots` row
4. If `|pnl_day| / prior_equity > RiskConfig.max_daily_loss_pct`: `UPDATE strategies SET status='halted'`

## 8. Test coverage

- `tests/unit/test_scheduler_calendars.py`
- `tests/unit/test_scheduler_runner.py`
- `tests/integration/test_scheduler_tick_job.py`
- `tests/integration/test_scheduler_ingest_job.py`
- `tests/integration/test_scheduler_poll_job.py`
- `tests/integration/test_scheduler_snapshot_job.py`
- `tests/integration/test_scheduler_registry.py`

## 9. Future

- Plan 7 adds: `refresh_promotion_status`, `drift_check`, `pre_open_health_check` jobs; `live` to `ACTIVE_MODES`
- Corporate-actions ingest (split_coef + dividend)
- Per-strategy cash ledger (replaces `capital - cost_basis` approximation)
- PostgresJobStore (when pause-while-running matters)
- FastAPI lifespan integration
- `broker_fill_id` dedup column migration
