# Card: Strategies + Strategy Detail

**Pillar:** Gateway (`api/strategies.py`) + Brain (`services/strategies_service.py`) + Interface (`frontend/src/pages/Strategies.tsx` + `StrategyDetail.tsx`)
**Status:** Implemented in Plan 10
**Spec:** Section 16 (Frontend Pages — Strategies + Strategy Detail rows), Section 14.3 (operator halt/unhalt action)

## 1. Purpose

The Strategies page is the registry table — one row per strategy with mode / status / market(s) / capital / equity / P&L today / P&L all-time / Sharpe / max DD / last signal, filterable by mode, status, market. The Strategy Detail page is the deep-dive: a header with mode/status badges + halt-or-unhalt button, then five tabs.

| Tab | Source |
|---|---|
| Performance | `/strategies/{name}/equity` — live + paper-twin overlay |
| Positions | `/strategies/{name}/positions` |
| Activity | `/strategies/{name}/activity` — signals + orders + fills merged + sorted |
| Criteria | `/strategies/{name}/criteria` — reuses Plan 7 `evaluate_promotion_criteria` |
| Config | `/strategies/{name}` config + promotion_criteria JSON |

## 2. API surface

| Endpoint | Returns |
|---|---|
| `GET /strategies` | `list[StrategyListItem]` |
| `GET /strategies/{name}` | `StrategyDetail` (404 if missing) |
| `GET /strategies/{name}/equity` | `StrategyEquityOverlay` |
| `GET /strategies/{name}/positions` | `list[StrategyPositionRow]` |
| `GET /strategies/{name}/activity` | `list[StrategyActivityItem]` (signals + orders + fills) |
| `GET /strategies/{name}/criteria` | `StrategyCriteriaResponse` (404 if missing) |
| `POST /strategies/{name}/halt` body=`{reason, by}` | 204 / 404 / 409 |
| `POST /strategies/{name}/unhalt` body=`{by}` | 204 / 404 / 409 |

## 3. Mutation cache invalidation

`useHaltStrategy` / `useUnhaltStrategy` invalidate:
- `["strategies"]` (registry refresh)
- `["strategies", name]` (every sub-query for the affected strategy)
- `["dashboard", "summary"]` (so Dashboard alerts refresh too)

## 4. Test coverage

- `tests/unit/test_strategies_service.py` — `merge_activity`, `_sharpe_from_pnl_series`, `_max_dd_from_equity` (7 tests)
- `tests/integration/test_strategies_endpoints.py` — list / detail-404 / detail-payload / equity / positions / activity-empty (6 tests)
- `tests/integration/test_strategy_halt_unhalt.py` — halt/unhalt roundtrip + 409 on re-halt / unhalt of non-halted / 404 on missing (4 tests)
- `frontend/src/components/__tests__/Tabs.test.tsx`
- `frontend/src/components/strategies/__tests__/StrategiesTable.test.tsx`
- `frontend/src/components/strategies/__tests__/HaltButton.test.tsx`
- `frontend/src/components/strategies/tabs/__tests__/CriteriaTab.test.tsx`

## 5. Future

- "Next tick" column in the table (needs scheduler-aware computation)
- Sortable columns
- Inline halt button per row (currently only in StrategyDetail header)
- Backtests tab (Plan 12)
