# Cash Ledger

Per-strategy cash tracking. Each strategy row in `strategies` carries
`cash_balance: Decimal` (`Numeric(18,4)`, mutated atomically on every
fill) and `cash_anchor_at: timestamptz | NULL` (when the current cash
balance was anchored — used by reconciliation to scope the fills it
sums). Replaces the day-zero derived formula
`capital_allocated − Σ(qty×avg_cost)` that was correct only before any
fees or realized P&L accrued.

## Lifecycle

| Event | Effect |
|---|---|
| Paper strategy onboarded (`scripts/onboard_strategies.py --capital N`) | `cash_balance := N`, `capital_allocated := N`, `cash_anchor_at := now()`. Idempotent: re-running on an already-initialized strategy is a no-op. |
| Promotion paper→live (`promotion_service.promote_strategy`) | Source strategy: `reset_cash_anchor(name, capital)` → `cash_balance := capital`, `cash_anchor_at := now()` (always writes; discards any paper history). Paper twin: just inserted with cash=0, so `initialize_cash(twin_name, capital)` writes. |
| Fill landed by poll job (`scheduler/jobs/poll.py::_apply_fill`) | `cash_balance += compute_fill_cash_delta(side, qty, price, fee)` (atomic UPDATE in same tx as fill insert). Anchor unchanged. |
| EOD snapshot (`scheduler/jobs/snapshot.py`) | Reads `cash_balance`, writes to `daily_snapshots.cash` + computes `equity = cash + market_value`. |
| Pre-trade cash check (`risk_service.apply_risk_caps`) | Reads `cash_balance` once at the start of a tick; mutates an in-memory `cash_remaining` as orders are evaluated. |
| Daily reconciliation (`scheduler/jobs/reconcile_cash.py`) | For each strategy with `cash_anchor_at IS NOT NULL`: recomputes expected = `capital_allocated + Σ(fills where filled_at >= cash_anchor_at)`. Drift > $0.01 → `ERROR` log + `cash_drift_detected` SSE event. |

## Public API (cash_ledger_service)

| Function | Sync/Async | Notes |
|---|---|---|
| `compute_fill_cash_delta(*, side, qty, price, fee) -> Decimal` | sync | Pure math. Used by live + backtest. |
| `initialize_cash(session, *, strategy_name, capital) -> Decimal` | async | Idempotent: writes (cash + anchor) iff `cash_balance == 0`. Returns final balance. Used by onboarding + paper-twin spawn. |
| `reset_cash_anchor(session, *, strategy_name, capital) -> Decimal` | async | Always writes (cash + anchor). Used by promotion when an existing paper strategy's cash must be replaced with new live capital. |
| `apply_fill_to_cash(session, *, strategy_name, side, qty, price, fee) -> Decimal` | async | Atomic UPDATE … RETURNING. Caller owns tx. |
| `get_cash_balance(session, *, strategy_name) -> Decimal` | async | Read. Raises `ValueError("strategy_not_found: …")` if absent. |

## Gotchas

- **Backtest stays in-memory.** `services/backtest/engine.py::_apply_fills` calls `compute_fill_cash_delta` but doesn't touch `strategies.cash_balance` — backtest cash is a running variable in the engine.
- **`cash_anchor_at` semantics.** Reconciliation only sums fills *after* this timestamp. For paper strategies that's onboarding; for promoted strategies that's promotion. Strategies with `cash_anchor_at IS NULL` are uninitialized and execution_engine refuses to operate them (`_compute_equity` raises `strategy_not_initialized`).
- **Cash currency is `strategy.capital_currency`.** Multi-currency cash math is out of scope. The dashboard surfaces cash in each strategy's `capital_currency` unconverted (per-strategy cards) and sums totals raw across currencies (DashboardTotals). FX conversion of dashboard totals remains a deferred follow-up.
- **Single-writer pattern.** Only the poll job's `_apply_fill` mutates `cash_balance` after initialization. No locks needed — Postgres serializes the UPDATE.
- **Negative cash is passed through unclamped.** Risk service trusts the ledger value; negative cash naturally refuses all buys (notional > cash_remaining is always true) while sells still work. Reconciliation will surface any drift > $0.01.

## Test coverage

- `tests/unit/test_cash_ledger_service.py` — pure `compute_fill_cash_delta` (6 cases)
- `tests/integration/test_cash_ledger_service.py` — `initialize_cash` / `reset_cash_anchor` / `apply_fill_to_cash` / `get_cash_balance` (8 cases)
- `tests/integration/test_poll_job.py::test_apply_fill_*` (buy + sell + dedup)
- `tests/integration/test_promotion_service.py` — `test_promote_resets_cash_on_live_strategy_with_prior_paper_history` + `test_promote_initializes_cash_on_paper_twin`
- `tests/integration/test_onboard_strategies.py` — `test_onboard_paper_strategy_with_capital_flag` + `test_onboard_idempotent_with_existing_cash`
- `tests/integration/test_scheduler_snapshot_job.py::test_snapshot_uses_ledger_cash_not_derived`
- `tests/integration/test_reconcile_cash_job.py` (match + drift + uninit-skip + pre-anchor-excluded)
