# Card: E2E Test Suite (Playwright)

**Pillar:** Test infrastructure
**Status:** Shipped 2026-05-17 (v1, local-only)
**Spec:** the e2e suite design spec (not published)

## 1. Purpose

Catch the regressions vitest can't see — Pydantic→TS wire mismatches, rendering crashes, broken navigation, SSE round-trip failures. Runs the actual frontend in actual Chromium against an actual backend talking to an actual Postgres test DB.

## 2. Public surface

| Command | Effect |
|---|---|
| `cd frontend && npm run test:e2e:install` | One-time: install Chromium for Playwright |
| `cd frontend && npm run test:e2e` | Run the suite (spawns backend + frontend webServer, seeds DB, runs tests, tears down) |
| `cd frontend && npm run test:e2e:ui` | Run in Playwright's interactive UI mode (great for debugging) |
| `frontend/playwright-report/index.html` | HTML report after each run; opens traces for failed tests |

## 3. Architecture

| Component | Detail |
|---|---|
| Test DB | `tradingtool_e2e` (dedicated DB, separate from pytest's `tradingtool_test` to avoid cross-suite pollution) |
| Backend (test) | `uvicorn :8301`, `POSTGRES_DB=tradingtool_e2e`, `ENABLE_SCHEDULER_LIFESPAN=false`, `SKIP_BROKER_PROBE=true`, `FRONTEND_ORIGIN=http://localhost:5194` |
| Frontend (test) | `vite dev :5194`, `VITE_API_BASE_URL=http://127.0.0.1:8301` |
| Seed | `scripts/e2e_seed.py` — invoked by Playwright `globalSetup`, idempotent |
| Browser | Chromium only (Desktop Chrome viewport) |
| Workers | 1 (serial; tests share the seeded state) |
| Retries | 0 (flake-hiding is bad) |

The live Docker stack (`:8300`/`:5193`/`tradingtool` DB) is untouched by an e2e run. Both blocks are registered in `docker-compose.yml`.

## 4. Test inventory (v1)

| File | Tests |
|---|---|
| `frontend/e2e/pages-smoke.spec.ts` | 7 — one per route, asserts heading + zero console errors |
| `frontend/e2e/dashboard.spec.ts` | 2 — metrics tiles render, strategy link navigates |
| `frontend/e2e/universe.spec.ts` | 1 — add VTI → row appears in same tab → remove |
| `frontend/e2e/strategies.spec.ts` | 1 — halt + unhalt round-trip |
| **Total** | **11** |

## 5. How to add a test

1. Pick the right file (one per page / flow). Create a new spec file in `frontend/e2e/` if the test doesn't belong to an existing flow.
2. Prefer `getByRole`, `getByText`, `getByLabel` over `data-testid`. Reserve testids for cases where multiple elements would match a generic selector (e.g., one halt button per strategy row).
3. If your test mutates state, add a defensive pre-step at the top that handles "prior run left state dirty". The universe + strategies tests show the pattern.
4. Run `npm run test:e2e <filename-fragment>` for a fast feedback loop on a single file.

## 6. Gotchas

- **Two test DBs.** pytest uses `tradingtool_test`, Playwright uses `tradingtool_e2e`. Both created by `docker/postgres-init.sh` on container init. Don't mix them.
- **Port conflicts.** If you're running `vite` or `uvicorn` manually on `:5194` / `:8301`, the test stack can't bind. Stop them first.
- **`SKIP_BROKER_PROBE=true`** is only in the Playwright webServer env. NEVER set in production — it bypasses the Alpaca live-asset check on universe adds. Documented in `docs/configuration.md`.
- **Mid-test failure poisoning.** A test that mutates state and crashes mid-way can leave the DB dirty. Defensive pre-steps handle this; if a new test mutates state, add the same pattern.
- **React Query invalidation timing.** Universe add/remove waits up to 10s for the React Query onSuccess cache invalidation to re-render the row. Locally this is sub-second.
- **Single worker.** Adding 30+ tests may require per-test DB isolation. v1's 11 tests work fine serial.
- **CORS.** The test backend needs `FRONTEND_ORIGIN=http://localhost:5194` so the test frontend (also on `:5194`) can call its API. Configured in `playwright.config.ts`.

## 7. Test coverage

- 11 e2e tests (all in `frontend/e2e/`)
- Existing vitest unit tests still cover component logic in isolation
- Existing pytest integration tests still cover backend API + service-layer logic

## 8. Future (v2 deltas)

- **CI:** GitHub Actions workflow on every PR
- **Visual regression:** `await expect(page).toHaveScreenshot()` on a curated set
- **News-layer flow test:** simulated news event → halt fires → dashboard alert appears (requires a test-only endpoint that injects `news_events` rows directly)
- **Per-test DB reset:** revisit at 30+ tests
