# Card: Strategies + Strategy Detail

**Pillar:** Gateway (`api/strategies.py`) + Brain (`services/strategies_service.py`) + Interface (`frontend/src/pages/Strategies.tsx` + `StrategyDetail.tsx`)
**Status:** Implemented in Plan 10
**Spec:** Section 16 (Frontend Pages — Strategies + Strategy Detail rows), Section 14.3 (operator halt/unhalt action)

## 1. Purpose

The Strategies page is the registry table: one row per strategy with mode, status, market(s), capital, equity, P&L today, P&L all-time, Sharpe, max DD, and last signal, filterable by mode, status, market, and shadow-twin visibility. The Strategy Detail page provides a KPI summary strip, halt/unhalt and demote actions, and six URL-synced tabs (`Performance`, `Positions`, `Activity`, `Criteria`, `Config`, `Quarantines`).

| Tab | Source |
|---|---|
| Performance | `/strategies/{name}/equity` (mode-aware paper or live-vs-twin overlay) + `/strategies/{name}/drift` (live drift KPIs) |
| Positions | `/strategies/{name}/positions` (cent-accurate prices, unrealized P&L, portfolio weights, and cash/equity footer) |
| Activity | `/strategies/{name}/activity` (signals, orders, and fills with kind filters) |
| Criteria | `/strategies/{name}/criteria` (reuses Plan 7 `evaluate_promotion_criteria`) |
| Config | `/strategies/{name}` config and promotion thresholds table |
| Quarantines | `/strategies/{name}/quarantines` active per-ticker news quarantines |

## 2. API surface

| Endpoint | Returns |
|---|---|
| `GET /strategies` | `list[StrategyListItem]` |
| `GET /strategies/{name}` | `StrategyDetail` (404 if missing) |
| `GET /strategies/{name}/equity` | `StrategyEquityOverlay` (`mode` + `live` + `paper`) |
| `GET /strategies/{name}/drift` | `StrategyDriftResponse` (404 if missing, 409 if not live) |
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
