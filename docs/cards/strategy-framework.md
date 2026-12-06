# Card: Strategy Framework

**Pillar:** Strategies (`src/tradingtool/strategies/`) + Brain (`src/tradingtool/services/strategy_onboarding.py`)
**Status:** Implemented in Plan 3
**Spec:** Sections 7 (Plugin Contract), 7.3 (Auto-discovery), 8 (Reference Strategy)

## 1. Purpose

Strategies are first-class plugins. Each lives in one file under `strategies/`, declares its metadata as class attributes, implements `generate_signals(asof, history, current_positions)`, and is auto-registered at import time. Dropping a new file and restarting picks it up; no manifest to edit.

## 2. Public surface

```python
from tradingtool.strategies import (
    register_strategy,  # decorator
    get_strategy,  # name → class
    list_strategies,  # all classes
)
from tradingtool.strategies.base import (
    BaseStrategy,  # ABC
    Cadence,  # DAILY_AFTER_CLOSE | WEEKLY_FRIDAY_CLOSE | MONTHLY_FIRST_BDAY | INTRADAY_15MIN
    RiskConfig,  # frozen per-strategy caps
    PromotionCriteria,  # frozen paper→live thresholds
)


@register_strategy
class MyStrategy(BaseStrategy):
    name = "my_strategy"
    markets = ["US"]
    cadence = Cadence.DAILY_AFTER_CLOSE
    universe = ["SPY", "QQQ"]
    lookback_bars = 60
    risk = RiskConfig()
    promotion_criteria = PromotionCriteria()

    def generate_signals(self, asof, history, current_positions):
        return [...]
```

**Subset invariant.** `strategy.universe` must be a subset of `market_universe[market]` for every market in `strategy.markets`. The pre-trade gate (`execution_engine.check_pre_trade`) refuses ticks where this is violated with `RejectionReason.GATE_UNIVERSE_NOT_SUBSET`. Onboarding (`scripts/onboard_strategies.py`) seeds missing tickers automatically via `market_universe_service.seed_from_strategies`.

## 3. The contract

Signals are pure functions of `(asof, history, current_positions)`:

- `asof`: trading-session date the scheduler computed for (already calendar-filtered).
- `history`: wide MultiIndex DataFrame; rows = asof, columns = `(ticker, field)` where field ∈ {open, high, low, close, volume}. Shape: `(lookback_bars, len(universe) * 5)`.
- `current_positions`: ticker → `Position` for this strategy (paper or live).

Returns `list[Signal]` where `Signal = TargetWeight | TargetShares | Exit`. The execution engine handles diff math against current positions; strategies always emit the *target* state.

**Pure function rule:** strategies don't call brokers, don't write to the DB, don't read from the filesystem. The same `generate_signals` runs in backtest (Plan 4), paper, and live — that's the signal-alignment guarantee that makes the promotion gate meaningful.

## 4. Auto-discovery

`strategies/__init__.py` runs `_discover_strategies()` at import time:

```python
for module_info in pkgutil.iter_modules(pkg.__path__):
    if module_info.name.startswith("_") or module_info.name == "base":
        continue
    importlib.import_module(f"tradingtool.strategies.{module_info.name}")
```

Each strategy module has a `@register_strategy` at top level, which executes during import and adds the class to `_REGISTRY: dict[str, type[BaseStrategy]]`.

To add a new strategy:

1. Create `src/tradingtool/strategies/<name>.py`.
2. Define a class subclassing `BaseStrategy` with `@register_strategy`.
3. Restart the process; `make onboard-strategies` creates the DB row.

## 5. Onboarding

Auto-discovery puts strategy *classes* in memory. The `strategies` table holds operator state (mode=paper/live, capital_allocated). `services/strategy_onboarding.py:ensure_strategy_rows(session)` bridges them:

- Discovers all registered classes via `list_strategies()`.
- For each: `INSERT ... ON CONFLICT (name) DO UPDATE`.
- INSERT defaults: `mode='paper'`, `status='enabled'`, `capital_allocated=0`, `capital_currency='EUR'`, `promotion_criteria=cls.promotion_criteria.model_dump()`.
- ON CONFLICT (existing row): updates `markets` + `promotion_criteria` only. Never overwrites `mode` / `status` / `capital_allocated` / `capital_currency` / `config` — those are operator-controlled.

CLI: `make onboard-strategies` (after every deploy that touches a strategy).

## 6. Reference strategy: `dual_momentum_weekly`

Antonacci-style. Each Friday after close, rank SPY/QQQ/EFA/EEM/IWM/GLD by 6-month total return; if the top performer beats SHY's, hold top 2 equally; otherwise 100% TLT.

Universe (8 tickers): SPY, QQQ, EFA, EEM, IWM, GLD (risk-on) + SHY (benchmark) + TLT (fallback).

Risk caps + promotion criteria use the framework defaults.

The Antonacci equity-curve regression test (annualized return within 1pp, max DD within 2pp of published) lives in Plan 4 (requires the backtest engine).

## 7. Defensive sleeve: `defensive_regime_daily`

Long-term regime filter. Each day after close, if SPY's last close strictly exceeds its 200-day SMA, hold 100% SPY; otherwise hold 100% TLT. Ties fall back to defensive — same strict-greater-than convention as `dual_momentum_weekly`.

Universe (2 tickers): SPY (benchmark) + TLT (defensive).

`risk.max_position_pct=1.0` (single-name 100% is intentional). Promotion criteria are framework defaults. The strategy is a single-file plugin: `src/tradingtool/strategies/defensive_regime_daily.py` (~70 lines), no shared `_lib` helpers — the SMA is one line of pandas.

## 8. Contrarian sleeve: `rsi2_mean_reversion_daily`

Connors RSI-2 on SPY with a 200-SMA trend filter. Enter `TargetWeight(SPY, 1.0)` when RSI(2) < 10 AND last close > SMA(200); emit `Exit(SPY)` when holding AND RSI(2) > 70; otherwise emit `[]` (the engine leaves untouched tickers alone — see `execution_engine.py::_targets_to_proposed_orders`).

Universe (1 ticker): SPY. The trend filter is essential — Connors entries below the 200-SMA historically chase drawdowns. Single-asset for v1 keeps capital sizing clean at €2k-per-strategy allocations.

RSI is computed inline (no `_lib/` helper yet — extract when a second strategy needs it). Closes are coerced to float64 at the RSI entry point because the DB-backed market_data source feeds `Decimal` values and numpy's `np.where` produces a mixed Decimal/float object array that crashes `.mean()` (regression test: `test_handles_decimal_close_series`).

## 9. Rotation sleeve: `sector_rotation_monthly`

Monthly top-3 of the 11 SPDR sector ETFs (XLK, XLF, XLE, XLV, XLP, XLY, XLI, XLB, XLU, XLRE, XLC) ranked by 3-month total return. Equal weight (1/3) on the chosen three; held sectors that fall out of the new top-3 are exited explicitly. Reuses `_lib/momentum.total_returns_per_ticker` + `rank_descending` (same primitives as `dual_momentum_weekly`).

Cadence is `MONTHLY_FIRST_BDAY`. `risk.max_position_pct=0.40` leaves headroom for drift between monthly rebalances (target is 1/3 ≈ 0.333). Lookback is 70 bars (63 trading-day window + 7-bar pre-holiday buffer).

Key correctness detail (encoded in `test_full_rotation_emits_three_exits_and_three_entries` and `test_partial_rotation_emits_one_exit`): the strategy emits explicit `Exit(ticker)` signals for held sectors that drop out of the top-3. Without those, the execution engine would leave the old positions in place — the rotation would degenerate into accumulation.

## 10. Test coverage

- `tests/unit/test_strategy_base.py` — `Cadence` / `RiskConfig` / `PromotionCriteria` value objects + `BaseStrategy` ABC enforcement
- `tests/unit/test_strategy_registry.py` — register / lookup / duplicate-name / unknown-name / auto-discovery walk
- `tests/unit/test_lib_momentum.py` — total return + ranking primitives (pure math)
- `tests/unit/test_dual_momentum_weekly.py` — known-fixture signal correctness (top-2 selection, TLT fallback, strict-greater-than tie behavior)
- `tests/unit/test_defensive_regime_daily.py` — SPY-above-SMA → SPY, below → TLT, tie → TLT, insufficient-history raises, registry lookup
- `tests/unit/test_rsi2_mean_reversion_daily.py` — entry (oversold + uptrend), no-entry (oversold + downtrend), exit (holding + overbought), hold-noop, Decimal-input regression
- `tests/unit/test_sector_rotation_monthly.py` — top-3 selection, full/partial rotation with explicit Exits, no-spurious-Exits-for-unheld-tickers
- `tests/integration/test_strategy_onboarding.py` — DB upsert + replay idempotency + operator-field preservation
