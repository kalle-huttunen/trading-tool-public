# Card: Drift Monitor

**Pillar:** Brain (`src/tradingtool/services/drift_monitor.py`, `services/scheduler/jobs/drift.py`, `services/system_kill_switch.py`)
**Status:** Implemented in Plan 7
**Spec:** Section 14.2 (Drift Monitor), Section 16 (Operational Runbook)

## 1. Purpose

Live trading is only safe if its decisions and economics match the paper twin that was promoted alongside it. The drift monitor compares each live strategy against its `{name}_paper_twin` over a 30-day rolling window and auto-halts the live strategy on threshold breach. A system-wide kill switch sits on top and halts every live strategy when aggregate live drawdown breaches `SYSTEM_MAX_LIVE_DRAWDOWN`.

## 2. Public surface

```python
from tradingtool.services.drift_monitor import compute_drift, DriftReport
from tradingtool.services.system_kill_switch import (
    is_live_kill_engaged,
    engage_live_kill_switch,
)

async with get_session() as session:
    report = await compute_drift(session=session, live_strategy_name="dual_momentum_weekly")
    # report.signal_match_pct, report.max_fill_price_diff_bps, report.pnl_gap_pct
```

The scheduler registers `drift_check_job` (cron `22:15` UTC daily) — it computes drift for every live strategy and halts on breach.

## 3. Metrics

| Metric | How it's computed |
|---|---|
| `signal_match_pct` | Per-asof set equality of `signals` rows (live vs paper twin). Mean across the window. `1.0` = perfect match. |
| `max_fill_price_diff_bps` | Max `\|live_price - paper_price\| / paper_price * 10000` across overlapping `(ticker, asof)` fills |
| `pnl_gap_pct` | `(live_pnl - paper_pnl) / abs(paper_pnl)` over the latest 30-day snapshot window |

Insufficient data (no live signals/fills/snapshots, no overlap) returns `0.0` so the halt logic doesn't fire on a strategy that hasn't traded yet.

## 4. Auto-halt thresholds (drift_check_job)

| Condition | Effect |
|---|---|
| `signal_match_pct < 1.0` | Halt — any signal divergence is a logic bug |
| `abs(pnl_gap_pct) > 0.05` | Halt — 5% economic divergence |
| Otherwise | Log `drift_check_ok` |

`max_fill_price_diff_bps` is logged but not currently a halt trigger (small slippage differences are expected). Promotion criteria can still consult it.

## 5. System-wide kill switch

`services/system_kill_switch.py` enforces aggregate live drawdown:

1. EOD snapshot job calls `_check_system_kill_switch` after writing snapshots.
2. `aggregate_live_equity_by_asof` sums live equity per asof.
3. `compute_aggregate_live_drawdown` returns `min(equity / running_max) - 1`.
4. If `abs(drawdown) > settings.system_max_live_drawdown`, `engage_live_kill_switch`:
   - UPSERTs `system_settings.live_kill_engaged = {"engaged": True, "reason": …, "at": …}`
   - Halts every live strategy (`UPDATE strategies SET status='halted' WHERE mode='live'`)
5. Pre-trade gate consults `is_live_kill_engaged` and refuses live orders with `GATE_SYSTEM_LIVE_KILL` while the flag is set.

Re-enabling is a manual operator action (clear the row or set `engaged=False`).

## 6. Test coverage

- `tests/integration/test_drift_monitor.py` — signal match / fill diff / pnl gap
- `tests/integration/test_drift_check_job.py` — auto-halt on threshold breach
- `tests/unit/test_system_kill_switch.py` — pure drawdown math
- `tests/integration/test_pre_trade_live_kill.py` — gate consultation

## 7. Future

- Surface drift + kill-switch state in the dashboard (Plan 9+)
- Configurable thresholds per strategy (currently hard-coded in `drift_check_job`)
- Sustained-vs-spike drawdown distinction (currently a single trigger)
