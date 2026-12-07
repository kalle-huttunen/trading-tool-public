# Card: Dashboard

**Pillar:** Gateway (`api/dashboard.py`) + Brain (`services/dashboard_service.py`) + Interface (`frontend/src/pages/Dashboard.tsx`)
**Status:** Implemented in Plan 9
**Spec:** Section 16 (Frontend Pages — Dashboard row)

## 1. Purpose

Single-glance home page. One endpoint (`GET /dashboard/summary`) returns everything the page needs: 4 headline metrics, a 30-day equity curve split by mode, per-strategy cards, and current operational alerts. The frontend's React Query hook polls every 60s and is additionally invalidated by the SSE bus (Plan 18) on snapshot_written and strategy_halted events.

## 2. Public surface

- API: `GET /dashboard/summary` → `DashboardSummary`
- Page: `/` (Dashboard)
- Hook: `useDashboardSummary()` (React Query, 60s refetch)

## 3. Aggregator layers

| Function | Tier | Reads | Returns |
|---|---|---|---|
| `compute_totals` | pure | equity curve | `DashboardTotals` |
| `max_drawdown_from_curve` | pure | equity curve | float |
| `build_strategy_cards` | pure (duck-typed) | strategies + snapshots | `list[StrategyCard]` |
| `build_equity_curve` | DB | `daily_snapshots` over 30d | `list[DashboardEquityPoint]` |
| `build_alerts` | DB | `strategies` halted + `system_settings.live_kill_engaged` + recent (24h) `news_events.action_taken='halt'` | `list[DashboardAlert]` |
| `get_dashboard_summary` | DB | everything | `DashboardSummary` |

Cash fields (`DashboardEquityPoint.cash_{live,paper}`, `DashboardTotals.total_cash{,_live,_paper}`, `StrategyCard.cash`) flow through the same aggregators that supply equity. They are sourced from `daily_snapshots.cash`, the EOD value written by the cash-ledger plan's snapshot job.

## 4. Wire format

Decimal fields cross the wire as strings (Pydantic default for `Decimal`); the frontend keeps them as strings until the format helpers in `frontend/src/lib/format.ts` render them.

`fx_converted` is `false` for v1: per-mode equity sums are accumulated in native strategy currency (`currency` field on `DashboardSummary`, defaulting to `USD` for US strategies) without FX conversion, and `_paper_twin` shadow strategies are excluded from aggregate paper totals and subordinated under their live parent cards. The Equity Curve card header labels native unconverted totals explicitly.

Cash totals carry the same "no FX" caveat as equity totals — per-strategy currencies are summed unconverted. Per-strategy cash on `StrategyCard.cash` renders in `strategy.capital_currency` natively.

`AlertKind` includes `"news_action"` (defensive news halts, pinned above generic strategy halts in the rendered list).

## 5. Test coverage

- `tests/unit/test_dashboard_service.py` — `compute_totals` + `max_drawdown_from_curve` + `build_strategy_cards`
- `tests/integration/test_dashboard_endpoint.py` — full DB seed → endpoint round-trip with `app.dependency_overrides[get_session_dep]`
- `frontend/src/lib/__tests__/format.test.ts` — money + signed money + pct helpers
- `frontend/src/components/dashboard/__tests__/StrategyCardGrid.test.tsx`
- `frontend/src/components/dashboard/__tests__/MetricsTiles.test.tsx`
- `frontend/src/components/dashboard/__tests__/AlertsList.test.tsx`

## 6. Future

- FX conversion to `REPORTING_CURRENCY` for both equity AND cash totals (per-strategy native ccy stays on cards)
- Sparkline per strategy card (recharts MiniArea)
- Date-range selector (currently fixed to 30 days)
