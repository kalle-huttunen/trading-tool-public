# Card: Backtests Page

**Pillar:** Gateway (`api/backtests.py`) + Brain (Plan 4 `services/backtest/`) + Interface (`frontend/src/pages/Backtests.tsx`)
**Status:** Implemented in Plan 12
**Spec:** Section 16 (Frontend Pages — Backtests)

## 1. Purpose

Run history table for `backtest_runs`. Click a row → modal showing summary stats, equity curve, and trades. Check 2+ rows → an overlay comparison chart appears. "Run new" form posts to `POST /backtests` which runs the engine synchronously against the DB market-data source and persists the row.

## 2. API surface

| Endpoint | Returns |
|---|---|
| `GET /backtests?strategy_name=` | `list[BacktestRunSummary]` (filterable) |
| `GET /backtests/{id}` | `BacktestRunDetail` (404 if missing) — full equity curve + trades + summary |
| `POST /backtests` body=`RunBacktestRequest` | 201 + `BacktestRunSummary`, runs synchronously |

`BacktestRunSummary` flattens the headline numbers (total_return, sharpe, max_drawdown) out of the `summary.summary` JSONB blob for cheap list rendering.

## 3. Test coverage

- `tests/integration/test_backtests_endpoints.py` — list (with and without filter), detail (200 + 404), run with unknown strategy returns 404

## 4. Future

- Async / job-queue execution for long backtests (today: synchronous on the request thread; OK for v1 since runs finish in seconds on the reference strategy)
- Trade-level filtering / sorting in the modal
- By-year breakdown chart
- Strategy selector dropdown sourced from `/strategies` (currently free-text)
