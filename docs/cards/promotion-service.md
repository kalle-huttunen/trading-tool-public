# Card: Promotion Service

**Pillar:** Brain (`src/tradingtool/services/promotion_service.py`)
**Status:** Implemented in Plan 7
**Spec:** Section 14 (Promotion Gate & Modes), Section 16 (Operational Runbook)

## 1. Purpose

A strategy in `mode='live'` must have a corresponding row in `strategy_promotion_log` — the promotion service is the only writer. It evaluates `PromotionCriteria` against current paper performance + the latest backtest, and on success atomically:

1. Inserts a promotion-log entry (audit)
2. Flips `strategies.mode` to `live`
3. Spawns a `{strategy}_paper_twin` strategy row that keeps shadowing the same logic in paper mode (input to the drift monitor)

The same service handles operator-driven live → paper demotion.

## 2. Public surface

```python
from tradingtool.services.promotion_service import (
    evaluate_promotion_criteria,
    promote_strategy,
    demote_strategy,
    PromotionError,
    PromotionCriteriaNotMet,
)

async with get_session() as session:
    evaluation = await evaluate_promotion_criteria(
        session=session, strategy_name="dual_momentum_weekly"
    )
    if evaluation.all_passed:
        await promote_strategy(
            session=session,
            strategy_name="dual_momentum_weekly",
            capital_eur=Decimal("5000"),
            performed_by="ops",
        )
        await session.commit()
```

CLIs:
- `make promote STRATEGY=dual_momentum_weekly CAPITAL=5000 BY=ops [FORCE=1]`
- `make demote STRATEGY=dual_momentum_weekly BY=ops REASON='drift breach'`

## 3. PromotionCriteria evaluators

| Criterion | Source | Pass rule |
|---|---|---|
| `min_paper_days` | `COUNT(DISTINCT daily_snapshots.asof WHERE mode='paper')` | `actual >= threshold` |
| `min_sharpe` | `sharpe_ratio` over paper equity curve | `actual >= threshold` |
| `max_drawdown` | `max_drawdown` over paper equity curve (signed) | `abs(actual) <= threshold` |
| `min_signal_match` | overlap of backtest trade dates vs paper signal dates | `actual >= threshold` |
| `max_paper_vs_backtest_pnl_drift` | `(paper_total_return - backtest_total_return) / abs(backtest_total_return)` | `abs(actual) <= threshold` |

Insufficient data (no backtest, <2 snapshots) returns `actual=None, passed=False, reason=…` — the gate stays shut by default.

## 4. Atomic promotion flow

`promote_strategy` is one DB transaction:

1. Load `strategies` row → raise `PromotionError` if missing or already live
2. `get_strategy(name)` → raise `PromotionError` if class can't resolve (DB drift)
3. `evaluate_promotion_criteria` → raise `PromotionCriteriaNotMet` if any fail (skipped with `force=True`)
4. Refuse if `{name}_paper_twin` already exists (stale state — operator must clean up)
5. `INSERT strategy_promotion_log` (capital + criteria_snapshot + performed_by)
6. `UPDATE strategies SET mode='live', capital_allocated=:capital`
7. `INSERT strategies` for the paper twin (`name={name}_paper_twin, mode='paper', status='enabled'`)
8. Caller commits

The twin shares the live strategy's class via `resolve_strategy_class` (suffix-stripping), so its signals come from the same code path.

## 5. Demotion

`demote_strategy` writes a log entry (`reason` captured in `criteria_snapshot`) and flips `mode='paper'`. **Open live positions are NOT auto-closed** — the operator decides.

## 6. Errors

| Exception | Meaning |
|---|---|
| `PromotionError` | Catch-all for state errors (missing row, already live, missing class, stale twin) |
| `PromotionCriteriaNotMet` | Evaluation failed; `.evaluation` is the full `CriteriaEvaluation` |

The CLI surfaces criterion-by-criterion failure with exit code 2; other errors exit 3.

## 7. Test coverage

- `tests/unit/test_promotion_criteria.py` — pure evaluators
- `tests/unit/test_strategy_class_resolver.py` — twin name resolution
- `tests/integration/test_promotion_service.py` — full atomic flow + force path
- `tests/integration/test_demotion_service.py` — live → paper + non-live refusal

## 8. Future

- Promotion UI (Plan 8+) — today the only entry points are the CLIs / scheduler
- `refresh_promotion_status` job to compute evaluations on a cadence and surface them in the dashboard
