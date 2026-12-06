# Card: Frontend Shell

**Pillar:** Interface (`frontend/`)
**Status:** Implemented in Plan 8
**Spec:** Section 16 (Frontend Pages), Section 18 (Operational Shape)

## 1. Purpose

The 7th pillar. Plan 8 stands up the React 19 + TypeScript + Tailwind shell — router, layout, theme tokens, API base, React Query, Vitest — so subsequent plans can drop domain pages onto a stable surface without re-deciding tech choices.

## 2. Public surface

- Dev server: `make frontend-dev` (Vite on `:5193` — registered in `docker-compose.yml`)
- Production build: `make frontend-build`
- Tests: `make frontend-test`
- Typecheck: `make frontend-typecheck`
- Lint: `make frontend-lint`
- API base URL: `VITE_API_BASE_URL` (defaults to `http://localhost:8300`)
- Allowed CORS origin on the backend: `FRONTEND_ORIGIN` (defaults to `http://localhost:5193`)

## 3. Architecture

- **Vite + React 19 + TypeScript** — strict TS (`noUncheckedIndexedAccess`, `noUnusedLocals/Parameters`)
- **react-router-dom v7** — `BrowserRouter` wraps an `AppLayout` route which renders `Sidebar` + `TopBar` + `<Outlet />`. The 8 spec routes are registered as children.
- **@tanstack/react-query v5** — single `QueryClient` (30s staleTime, no refetch-on-focus). Domain hooks live in `src/api/hooks/`.
- **Tailwind 3 + CSS variables** — `tailwind.config.ts` reads colors from `--color-*` custom properties on `:root` so a future light-theme toggle is one file change.
- **lucide-react** for icons (sidebar nav)

## 4. Page routes

| Route | Component | Plan 8 state |
|---|---|---|
| `/` | `Dashboard` | Real — metrics + equity curve + strategy cards + alerts (Plan 9) |
| `/strategies` | `Strategies` | Real — registry table + filters (Plan 10) |
| `/strategies/:name` | `StrategyDetail` | Real — 5-tab deep dive + halt/unhalt (Plan 10) |
| `/promotion` | `PromotionCenter` | Real — candidates + Promote-to-Live modal + log (Plan 11) |
| `/backtests` | `Backtests` | Real — runs table + detail modal + run form + comparison overlay (Plan 12) |
| `/universe` | `Universe` | Real — tabs per market, ticker + last-ingest table (Plan 13) |
| `/markets` | `Markets` | Real — registry with last-ingest dates (Plan 13) |
| `/settings` | `Settings` | Real — read-only env inspector with masked secrets (Plan 13) |

## 5. API client

`src/api/_base.ts` exports `apiFetch<T>(path, init?)` — thin JSON wrapper that throws `ApiError` (carrying `status` + parsed `body`) on non-2xx. `src/api/health.ts` + `src/api/hooks/useHealth.ts` show the canonical pattern for layering typed fetchers + React Query hooks.

## 6. Test coverage

- `src/components/__tests__/Card.test.tsx` — title/children + className merge + header-omitted branch
- `src/components/__tests__/Sidebar.test.tsx` — 7 visible nav links + active-route styling
- `src/api/__tests__/_base.test.ts` — apiFetch parses JSON / throws ApiError on 4xx + 5xx
- `src/api/hooks/__tests__/useHealth.test.tsx` — useHealth returns parsed payload via mocked fetch
- `tests/integration/test_cors_health.py` (backend side — CORS allow-origin header)

## 7. Future

- Plan 9: Dashboard widgets (equity curve, today's P&L, alerts) + the supporting `/dashboard` endpoint
- Plan 10: Strategies / StrategyDetail with the activity timeline
- Plan 11: Promotion Center (the daily-driver UI)
- Theme toggle (light/dark) — already structured via CSS variables
- Playwright suite for the promotion flow (spec sec 17)
