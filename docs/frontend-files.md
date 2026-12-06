# Frontend Files

One line per file. Updated as plans land.

## frontend/

- `package.json` — deps + scripts (dev/build/test/typecheck/lint)
- `tsconfig.json` + `tsconfig.app.json` + `tsconfig.node.json` — strict TS (noUncheckedIndexedAccess, no unused)
- `vite.config.ts` — Vite + React plugin + `/api` proxy to FastAPI
- `vitest.config.ts` — jsdom + globals + setup file
- `tailwind.config.ts` — theme tokens via CSS variables
- `postcss.config.cjs` — autoprefixer + Tailwind
- `eslint.config.js` — flat config (typescript-eslint + react-hooks + react-refresh)
- `index.html` — Vite entry
- `.env.example` — `VITE_API_BASE_URL`
- `Dockerfile` — node:20-alpine for docker-compose

## frontend/src/

- `main.tsx` — React root; wraps `App` in `QueryClientProvider` + `BrowserRouter`
- `App.tsx` — `<Routes>` for the 8 spec routes inside `AppLayout`
- `index.css` — Tailwind directives + dark CSS variables on `:root`
- `vite-env.d.ts` — `ImportMetaEnv` augmentation

## frontend/src/lib/

- `queryClient.ts` — single `QueryClient` (30s staleTime, no refetch-on-focus)
- `format.ts` — `formatMoney`, `formatSignedMoney`, `formatPct` (v1 formatting source)

## frontend/src/api/

- `_base.ts` — `apiFetch<T>` + `ApiError`
- `health.ts` — `fetchHealth()` typed against `/health`
- `hooks/useHealth.ts` — `useHealth()` React Query hook
- `dashboard.ts` — `fetchDashboardSummary()` typed against `/dashboard/summary`
- `hooks/useDashboardSummary.ts` — `useDashboardSummary()` React Query hook (60s refetch)
- `strategies.ts` — 6 read fetchers (`fetchStrategies`, `fetchStrategyDetail/Equity/Positions/Activity/Criteria`) + `postHaltStrategy` / `postUnhaltStrategy`
- `hooks/useStrategies.ts` + 5 per-strategy read hooks + `hooks/useStrategyMutations.ts` (halt/unhalt with cache invalidation)
- `realtime.tsx` — RealtimeProvider component + EVENT_HANDLERS map + useRealtimeStatus hook (Plan 18)
- `universe.ts` — fetchUniverse + addTicker + removeTicker + fetchUniverseHistory
- `hooks/useUniverse.ts` — useUniverse + useUniverseHistory + useAddTicker + useRemoveTicker

## frontend/src/types/

- `health.ts` — `HealthResponse` (status, live_trading_enabled, reporting_currency, database)
- `dashboard.ts` — `DashboardSummary` + `DashboardTotals` + `StrategyCard` + `DashboardAlert` + `DashboardEquityPoint`
- `strategies.ts` — `StrategyListItem` + `StrategyDetail` + `StrategyEquityOverlay/Row` + `StrategyPositionRow` + `StrategyActivityItem` + `StrategyCriterionResult/Response`

## frontend/src/components/

- `AppLayout.tsx` — Sidebar + TopBar + `<Outlet />`
- `Sidebar.tsx` — 7-item nav using lucide icons (StrategyDetail isn't a sidebar entry)
- `TopBar.tsx` — header bar with `<HealthPill>` on the right; gains the `· STREAM` chip driven by `useRealtimeStatus` (Plan 18)
- `HealthPill.tsx` — renders `useHealth()` state as a `<Badge>`
- `Card.tsx` — surface primitive with optional title + right slot
- `Badge.tsx` — pill primitive (ok / warn / error / neutral)
- `Button.tsx` — themed button (primary / secondary / danger / **warning**) [warning variant added Plan 17]
- `Modal.tsx` — modal primitive; gained `dismissable={false}` prop in Plan 17
- `Tabs.tsx` — generic tab bar with role=tab / aria-selected (used by StrategyDetail)

## frontend/src/components/dashboard/

- `MetricsTiles.tsx` — 4 stat cards (total equity, today's P&L live, 30d P&L, max DD)
- `EquityCurve.tsx` — recharts AreaChart, live + paper overlay
- `StrategyCardGrid.tsx` — per-strategy cards linking to /strategies/:name
- `AlertsList.tsx` — current halted strategies + system kill switch

## frontend/src/components/strategies/

- `StrategiesTable.tsx` — 11-column registry table with mode/status badges
- `StrategyFilters.tsx` — Mode / Status / Market select filters
- `HaltButton.tsx` — operator halt/unhalt toggle (uses useStrategyMutations)

## frontend/src/components/strategies/tabs/

- `PerformanceTab.tsx` — recharts overlay of live + paper-twin equity curves
- `PositionsTab.tsx` — current positions table
- `ActivityTab.tsx` — signals + orders + fills timeline
- `CriteriaTab.tsx` — promotion criteria pass/fail list
- `ConfigTab.tsx` — side-by-side JSON dumps (config + promotion_criteria)

## frontend/src/components/universe/

- `UniverseAddModal.tsx` — add-ticker modal with ticker/who/reason fields and inline ApiError surface
- `UniverseRow.tsx` — table row with disabled-when-used Remove button + inline confirm
- `UniverseHistoryCard.tsx` — collapsible audit log, lazy-loaded on expand

## frontend/src/components/settings/

- `SettingsReadOnlyTable.tsx` — read-only env-row table, filtered to writable=false
- `AcknowledgeModal.tsx` — reusable safety-critical confirmation modal (red/yellow variants)
- `WritableSettingForm.tsx` — generic kill-switch form (bool/int), localStorage changed_by, AcknowledgeModal on false→true / cap-up, warning banner
- `SettingsHistoryCard.tsx` — collapsible per-key audit-log card, lazy-loaded

## frontend/src/pages/

- `_PagePlaceholder.tsx` — Shared "Coming soon" placeholder
- `Dashboard.tsx` — Real card showing `<HealthPill>` (widgets land Plan 9)
- `Strategies.tsx` — Real: registry table + filters (Plan 10)
- `StrategyDetail.tsx` — Real: 5-tab deep dive + halt/unhalt button (Plan 10)
- `PromotionCenter.tsx` — Stub
- `Backtests.tsx` — Stub
- `Universe.tsx` — Stub
- `Markets.tsx` — Stub
- `Settings.tsx` — Stub

## frontend/src/test/

- `setup.ts` — Vitest globals + jest-dom matchers + `cleanup` after each test

## frontend/src/**/__tests__/

- `components/__tests__/Card.test.tsx` — Card title/children + className merge
- `components/__tests__/Sidebar.test.tsx` — 7 nav links + active state styling
- `api/__tests__/_base.test.ts` — apiFetch parses JSON / throws ApiError on 4xx + 5xx
- `api/hooks/__tests__/useHealth.test.tsx` — useHealth returns parsed payload via mocked fetch
- `lib/__tests__/format.test.ts` — money / signed-money / pct helpers
- `components/dashboard/__tests__/StrategyCardGrid.test.tsx` — card link routing + halted badge + empty state
- `components/dashboard/__tests__/AlertsList.test.tsx` — empty + multi-alert branches
- `components/__tests__/Tabs.test.tsx` — active content + onChange
- `components/strategies/__tests__/StrategiesTable.test.tsx` — row link routing + empty state
- `components/strategies/__tests__/HaltButton.test.tsx` — POSTs /halt or /unhalt depending on state
- `components/strategies/tabs/__tests__/CriteriaTab.test.tsx` — criteria list + verdict header
- `components/settings/__tests__/AcknowledgeModal.test.tsx` — dismissable=false enforcement + variant rendering
- `components/settings/__tests__/WritableSettingForm.test.tsx` — bool/int form + modal trigger + warning banner
- `components/settings/__tests__/SettingsHistoryCard.test.tsx` — collapsible + lazy-load
- `pages/__tests__/Settings.test.tsx` — coordinator renders three sections + history cards
- `api/__tests__/realtime.test.tsx` — vitest with MockEventSource: handler-map invalidations + status hook + unmount cleanup (Plan 18)
