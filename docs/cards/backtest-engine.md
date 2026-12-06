# Card: Backtest Engine

**Pillar:** Brain (`src/tradingtool/services/backtest/`)
**Status:** Implemented in Plan 4
**Spec:** Section 11 (Backtest Engine), Section 8 (Validation hook — partial)

## 1. Purpose

Custom daily-resolution backtest engine. Runs `strategy.generate_signals` against historical bars exactly as the live tick would call it. Result is a `BacktestResult` containing the equity curve, trades, summary metrics, and a per-year breakdown — persisted as one row in `backtest_runs`.

The reason for a custom engine (not vectorbt / backtrader / similar): the spec's **signal-alignment guarantee** — the same `generate_signals` code path runs in backtest, paper, and live. A library would force the strategy to fit its idioms; backtest and live would then diverge and the "did the backtest predict paper" comparison would become meaningless.

## 2. Public surface

```python
from tradingtool.services.backtest import (
    run_backtest,  # the main entry point
    save_backtest_result,  # persist BacktestResult → backtest_runs
    BacktestResult,  # value object
    DBMarketDataSource,  # production data source
    InMemoryMarketDataSource,  # tests
)

# Production usage (CLI: `make backtest STRATEGY=... START=... END=... EQUITY=...`)
async with get_session() as session:
    market_data = DBMarketDataSource(session=session)
    result = await run_backtest(
        strategy=DualMomentumWeekly(),
        start=date(2024, 1, 1),
        end=date(2025, 1, 1),
        initial_equity=Decimal("10000"),
        market_data=market_data,
        slippage_bps=5.0,
        commission_per_share=Decimal("0"),
    )
    await save_backtest_result(session=session, result=result)
    await session.commit()
```

## 3. Loop shape (spec sec 11.2)

```
for asof in market_data.trading_days(market_code, start, end):
    mark positions to market at asof.close
    record EquityPoint
    if asof is a tick date and not the last day:
        history = market_data.history_window(asof, universe, lookback_bars)
        signals = strategy.generate_signals(asof, history, current_positions)
        next_open = market_data.next_open_prices(asof, universe)
        orders = _signals_to_orders(signals, positions, equity, next_open)
        fills = simulate_fills(orders, next_open, slippage_bps, commission)
        apply fills → positions, cash, trades
```

Last-day signals are deliberately *not* filled: there is no next-day open. The strategy still ticks (for logging) but no orders execute.

## 4. Fill simulation (spec sec 11.3)

- Orders submitted on `asof` fill at `asof+1` open.
- Slippage: `slippage_bps` basis points adverse to the trade direction (buyer pays mid * (1 + bps/10000); seller receives mid * (1 - bps/10000)).
- Commission: `commission_per_share * |qty|`. Alpaca = 0; configurable for other brokers and tests.
- Out of scope for v1: partial fills, market-impact models, hard-to-borrow, intraday backtests, options.

## 5. Metrics

The `BacktestSummary` carries the spec-mandated metrics:

| Field | Formula |
|---|---|
| `total_return` | `final_equity / initial_equity - 1` |
| `annualized_return` | `(1 + total_return) ** (252 / n_days) - 1` |
| `sharpe` | `mean(daily_returns) / std(daily_returns) * sqrt(252)` |
| `sortino` | uses only negative daily returns for the denominator |
| `calmar` | `annualized_return / abs(max_drawdown)` |
| `max_drawdown` | most negative `equity / cummax(equity) - 1` |
| `max_drawdown_duration_days` | longest consecutive run below previous high |
| `win_rate` | fraction of closed trades with positive PnL |
| `avg_win` / `avg_loss` | mean fractional PnL among winners / losers |
| `avg_gross_exposure` | mean(invested_capital / equity) across days |
| `turnover` | annualized `sum(\|trade_notional\|) / mean(equity)` |
| `total_fees` | sum of all trade fees |

Degenerate cases (zero variance, no trades) return 0.0 rather than NaN — keeps callers from special-casing.

## 6. Persistence

`save_backtest_result` writes one row to `backtest_runs`:

| Column | Source |
|---|---|
| `strategy_name`, `start_date`, `end_date`, `initial_equity`, `config_hash` | Top-level fields of BacktestResult |
| `equity_curve` (JSONB) | `{"points": [EquityPoint, ...]}` |
| `summary` (JSONB) | `{"summary": BacktestSummary, "trades": [...], "by_year": {...}, "slippage_bps": ..., "commission_per_share": ...}` |
| `run_at` | server `now()` |

`config_hash` is a SHA-256 of every input that affects the result (strategy name + universe + lookback + risk + criteria, start/end, equity, slippage, commission). Same inputs → same hash, regardless of when the run happens.

## 7. Test coverage

- `tests/unit/test_backtest_result.py` — value objects + JSON round-trip
- `tests/unit/test_backtest_data_source_in_memory.py` — InMemoryMarketDataSource protocol behavior
- `tests/integration/test_backtest_data_source_db.py` — DBMarketDataSource round-trip via market_data_daily
- `tests/unit/test_backtest_fills.py` — next-day open + slippage + commission
- `tests/unit/test_backtest_metrics.py` — Sharpe / Sortino / Calmar / max DD on known curves
- `tests/unit/test_backtest_engine_loop.py` — engine plumbing on a deterministic fixture
- `tests/integration/test_backtest_persistence.py` — save_backtest_result writes the right JSONB shape
- `tests/integration/test_backtest_end_to_end.py` — full run of dual_momentum_weekly on synthetic bars

## 8. Future

- **Antonacci literature comparison.** Spec sec 8 mentions a regression test that asserts the equity curve matches Antonacci's published numbers (annualized return within 1pp, max DD within 2pp). That requires:
  1. Real historical bars for the 8-ticker universe over a multi-year window — pending Plan 6's scheduler regularly ingesting via Alpaca, or a one-shot CSV fixture.
  2. The numbers from Antonacci's book.
  When both are available, add `tests/integration/test_dual_momentum_antonacci_regression.py` — same shape as `test_backtest_end_to_end.py` but with a real-prices fixture and tolerance-based asserts.
- **Risk-cap-aware signal-to-order.** Today the engine has its own `_signals_to_orders`. Plan 5's execution engine will define `signals_to_orders` with risk caps; the backtest will reuse it so paper / live / backtest stay aligned.
- **Multi-strategy / portfolio-level backtests.** Out of v1 scope.
