# Card: Promotion Center

**Pillar:** Gateway (`api/promotion.py`) + Brain (`services/promotion_view_service.py` + Plan 7 `promotion_service.py`) + Interface (`frontend/src/pages/PromotionCenter.tsx`)
**Status:** Implemented in Plan 11
**Spec:** Section 16 (Frontend Pages — Promotion Center)

## 1. Purpose

The daily-driver page. Paper strategies are listed with their `PromotionCriteria` evaluation (✓/✗ per criterion + 30d/all-time paper P&L). The "Promote to Live" button is disabled unless every criterion passes. Clicking opens a modal confirming the capital amount before posting to `POST /promotion/{name}`. A recent-promotions table renders below.

## 2. API surface

| Endpoint | Returns |
|---|---|
| `GET /promotion/candidates` | `list[PromotionCandidate]` — paper strategies (excluding `*_paper_twin`) with `StrategyCriteriaResponse` |
| `GET /promotion/log` | `list[PromotionLogEntry]` — last 20 rows of `strategy_promotion_log` |
| `POST /promotion/{name}` body=`{capital_eur, by, force}` | 204 / 422 (criteria not met) / 409 |
| `POST /promotion/{name}/demote` body=`{by, reason, close_positions}` | `DemoteResponse` (`positions_closed`) / 409 |

## 3. Wiring + cache invalidation

`usePromote` invalidates `["promotion"]`, `["strategies"]`, and `["dashboard", "summary"]` on success so the registry, dashboard alerts, and promotion log all refresh.

## 4. Test coverage

- `tests/integration/test_promotion_endpoints.py` — candidates excludes twins, log returns rows, promote rejects without criteria (422), force overrides (204)
- `frontend/src/components/__tests__/Modal.test.tsx`
- `frontend/src/components/promotion/__tests__/CandidateCard.test.tsx`

## 5. Future

- Playwright end-to-end suite for the promotion flow (spec section 17)
- Force-override toggle in the modal (currently always sends `force: false`)
- Show reason text inline for failing criteria
