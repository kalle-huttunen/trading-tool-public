"""Backtest engine main loop.

Public surface: `run_backtest(strategy, start, end, ...)` → BacktestResult.

Loop (spec section 11.2):

  for asof in trading_days:
    - mark current positions to market at asof.close, record EquityPoint
    - if asof is a strategy tick date and not the final day:
        history = market_data.history_window(asof, universe, lookback)
        signals = strategy.generate_signals(asof, history, positions_view)
        target_weights = {ticker: weight} from signals
        next_open = market_data.next_open_prices(asof, universe)
        orders = _signals_to_orders(target_weights, positions, equity, next_open)
        fills = simulate_fills(orders, next_open, slippage_bps, commission)
        apply fills → positions, cash, trades
"""

from __future__ import annotations

import hashlib
import json
import logging
from datetime import date
from decimal import Decimal

from tradingtool.schemas import Position
from tradingtool.services.backtest.data_source import MarketDataSource
from tradingtool.services.backtest.fills import SimulatedFill, simulate_fills
from tradingtool.services.backtest.metrics import (
    annualized_return,
    avg_gross_exposure,
    avg_win_avg_loss,
    calmar,
    max_drawdown,
    max_drawdown_duration_days,
    sharpe_ratio,
    sortino_ratio,
    total_return,
    turnover,
    win_rate,
)
from tradingtool.services.backtest.result import (
    BacktestResult,
    BacktestSummary,
    EquityPoint,
    Trade,
)
from tradingtool.services.cash_ledger_service import compute_fill_cash_delta
from tradingtool.strategies.base import BaseStrategy, Cadence

logger = logging.getLogger(__name__)


async def run_backtest(
    *,
    strategy: BaseStrategy,
    start: date,
    end: date,
    initial_equity: Decimal,
    market_data: MarketDataSource,
    slippage_bps: float = 5.0,
    commission_per_share: Decimal = Decimal("0"),
) -> BacktestResult:
    """Run the backtest loop and return a BacktestResult.

    Implementation honors spec sec 11.2/11.3 — orders fill at next-day
    open, no look-ahead. The strategy never touches market_data directly;
    everything flows through the engine.
    """
    if len(strategy.markets) != 1:
        raise NotImplementedError(
            f"Multi-market backtests are not in v1 scope; got {strategy.markets}"
        )
    market_code = strategy.markets[0]

    days = await market_data.trading_days(market_code, start, end)
    if not days:
        raise ValueError(
            f"no trading days for market_code={market_code} in [{start}, {end}]; "
            "did you run `make ingest`?"
        )

    universe = _universe_as_list(strategy)

    # Engine state.
    cash: Decimal = initial_equity
    positions: dict[str, _OpenPosition] = {}
    equity_curve: list[EquityPoint] = []
    open_trades: dict[str, _OpenTrade] = {}
    closed_trades: list[Trade] = []
    pnl_cum: Decimal = Decimal("0")
    prev_equity: Decimal = initial_equity

    for i, asof in enumerate(days):
        # Mark-to-market using `asof`'s close.
        close_prices = await _close_prices_at(market_data, asof, universe)
        equity = cash + sum(
            (p.qty * close_prices.get(t, p.last_price) for t, p in positions.items()),
            start=Decimal("0"),
        )
        pnl_day = equity - prev_equity if equity_curve else Decimal("0")
        pnl_cum += pnl_day
        prev_equity = equity
        drawdown = _running_drawdown(equity_curve, equity)
        equity_curve.append(
            EquityPoint(
                asof=asof,
                equity=equity,
                cash=cash,
                pnl_day=pnl_day,
                pnl_cum=pnl_cum,
                drawdown=drawdown,
            )
        )
        # Tick? Last day? → no tick (we can't fill at next open).
        is_last_day = i == len(days) - 1
        if is_last_day:
            continue
        if not _is_tick_date(strategy.cadence, asof):
            continue
        try:
            history = await market_data.history_window(
                asof=asof, tickers=universe, lookback=strategy.lookback_bars
            )
        except KeyError as exc:
            # Insufficient bars (e.g., before ingest started). Skip the tick.
            logger.warning("backtest_skip_tick asof=%s reason=%s", asof, exc)
            continue
        if len(history) < strategy.lookback_bars:
            logger.warning(
                "backtest_skip_tick_short_history asof=%s have=%d need=%d",
                asof,
                len(history),
                strategy.lookback_bars,
            )
            continue
        signals = strategy.generate_signals(
            asof=asof,
            history=history,
            current_positions=_positions_view(positions, close_prices),
        )
        next_open = await market_data.next_open_prices(asof=asof, tickers=universe)
        if next_open is None:
            logger.info("backtest_skip_tick_no_next_open asof=%s", asof)
            continue
        # Use the shared signals_to_orders (Plan 5) so backtest + live use
        # the same sizing + risk-cap logic. The backtest skips submit_orders
        # entirely (we have simulate_fills instead).
        from tradingtool.services.execution_engine import signals_to_orders

        domain_orders = signals_to_orders(
            signals=signals,
            current_positions={t: p.qty for t, p in positions.items()},
            equity=equity,
            cash=cash,
            sizing_prices=next_open,
            risk_config=strategy.risk,
            strategy_name=strategy.name,
            market_code=strategy.markets[0],
            mode="paper",
            quarantined_tickers=set(),
        )
        # Filter to accepted orders + convert to fill-simulator tuple shape.
        order_tuples = [
            (o.ticker, o.side, o.qty) for o in domain_orders if o.status == "submitting"
        ]
        fills = simulate_fills(
            orders=order_tuples,
            next_open_prices=next_open,
            slippage_bps=slippage_bps,
            commission_per_share=commission_per_share,
        )
        cash = _apply_fills(
            fills=fills,
            cash=cash,
            positions=positions,
            open_trades=open_trades,
            closed_trades=closed_trades,
            fill_date=days[i + 1],
        )

    # Convert remaining open trades into Trade objects with no exit.
    trades_final: list[Trade] = list(closed_trades)
    for ticker, open_t in open_trades.items():
        trades_final.append(
            Trade(
                ticker=ticker,
                entry_date=open_t.entry_date,
                entry_price=open_t.entry_price,
                qty=open_t.qty,
                side="long" if open_t.qty > 0 else "short",
                exit_date=None,
                exit_price=None,
                pnl=None,
                fees=open_t.fees,
            )
        )

    summary = _build_summary(
        initial_equity=initial_equity,
        equity_curve=equity_curve,
        trades=trades_final,
    )
    by_year = _by_year(equity_curve)
    config_hash = _compute_config_hash(
        strategy=strategy,
        start=start,
        end=end,
        initial_equity=initial_equity,
        slippage_bps=slippage_bps,
        commission_per_share=commission_per_share,
    )
    return BacktestResult(
        strategy_name=strategy.name,
        start=start,
        end=end,
        initial_equity=initial_equity,
        slippage_bps=slippage_bps,
        commission_per_share=commission_per_share,
        config_hash=config_hash,
        equity_curve=equity_curve,
        trades=trades_final,
        summary=summary,
        by_year=by_year,
    )


# ============================================================================
# Internals
# ============================================================================


class _OpenPosition:
    __slots__ = ("qty", "last_price")

    def __init__(self, qty: Decimal, last_price: Decimal) -> None:
        self.qty = qty
        self.last_price = last_price


class _OpenTrade:
    __slots__ = ("entry_date", "entry_price", "qty", "fees")

    def __init__(
        self,
        *,
        entry_date: date,
        entry_price: Decimal,
        qty: Decimal,
        fees: Decimal,
    ) -> None:
        self.entry_date = entry_date
        self.entry_price = entry_price
        self.qty = qty
        self.fees = fees


def _universe_as_list(strategy: BaseStrategy) -> list[str]:
    """Static-list universes only in v1; UniverseFn deferred."""
    return list(strategy.universe)


async def _close_prices_at(
    market_data: MarketDataSource, asof: date, tickers: list[str]
) -> dict[str, Decimal]:
    """Closes for the given asof. Returns whatever the source has;
    callers fall back to last-known prices for missing tickers."""
    try:
        window = await market_data.history_window(asof=asof, tickers=tickers, lookback=1)
    except KeyError:
        return {}
    result: dict[str, Decimal] = {}
    for ticker in tickers:
        try:
            close = window[(ticker, "close")].iloc[-1]
        except (KeyError, IndexError):
            continue
        result[ticker] = Decimal(str(close))
    return result


def _is_tick_date(cadence: Cadence, asof: date) -> bool:
    if cadence == Cadence.DAILY_AFTER_CLOSE:
        return True
    if cadence == Cadence.WEEKLY_FRIDAY_CLOSE:
        # Friday = weekday 4. The engine assumes ingest only feeds trading days;
        # if a Friday is a holiday, the strategy simply skips that week.
        return asof.weekday() == 4
    if cadence == Cadence.MONTHLY_FIRST_BDAY:
        return asof.day <= 7 and asof.weekday() < 5
    if cadence == Cadence.INTRADAY_15MIN:
        raise NotImplementedError("intraday cadence is not in the daily backtest scope")
    return False


def _positions_view(
    positions: dict[str, _OpenPosition],
    close_prices: dict[str, Decimal],
) -> dict[str, Position]:
    """Build the read-only `current_positions` dict the strategy sees."""
    view: dict[str, Position] = {}
    for ticker, pos in positions.items():
        last = close_prices.get(ticker, pos.last_price)
        view[ticker] = Position(
            strategy_name="<backtest>",
            market_code="<backtest>",
            mode="paper",
            ticker=ticker,
            qty=pos.qty,
            avg_cost=pos.last_price,  # for backtest, fill price IS the avg cost
            last_price=last,
            market_value=pos.qty * last,
            currency="USD",
            updated_at=None,
        )
    return view


def _apply_fills(
    *,
    fills: list[SimulatedFill],
    cash: Decimal,
    positions: dict[str, _OpenPosition],
    open_trades: dict[str, _OpenTrade],
    closed_trades: list[Trade],
    fill_date: date,
) -> Decimal:
    """Apply a list of fills to engine state. Returns updated cash."""
    for fill in fills:
        cash += compute_fill_cash_delta(
            side=fill.side, qty=fill.qty, price=fill.price, fee=fill.commission
        )
        if fill.side == "buy":
            existing = positions.get(fill.ticker)
            if existing is None:
                positions[fill.ticker] = _OpenPosition(qty=fill.qty, last_price=fill.price)
                open_trades[fill.ticker] = _OpenTrade(
                    entry_date=fill_date,
                    entry_price=fill.price,
                    qty=fill.qty,
                    fees=fill.commission,
                )
            else:
                # Adding to a long position; average up.
                total_qty = existing.qty + fill.qty
                avg = ((existing.qty * existing.last_price) + (fill.qty * fill.price)) / total_qty
                existing.qty = total_qty
                existing.last_price = avg
                open_trades[fill.ticker].fees += fill.commission
        else:  # sell
            existing = positions.get(fill.ticker)
            if existing is None:
                # Short opens — not in v1 scope but harmless to model symmetrically.
                positions[fill.ticker] = _OpenPosition(qty=-fill.qty, last_price=fill.price)
                open_trades[fill.ticker] = _OpenTrade(
                    entry_date=fill_date,
                    entry_price=fill.price,
                    qty=-fill.qty,
                    fees=fill.commission,
                )
            else:
                if fill.qty < existing.qty:
                    existing.qty -= fill.qty
                    open_trades[fill.ticker].fees += fill.commission
                else:
                    # Fully closed (qty matches) or flipped to short.
                    excess = fill.qty - existing.qty
                    open_t = open_trades.pop(fill.ticker)
                    pnl = (fill.price - open_t.entry_price) * open_t.qty - (
                        open_t.fees + fill.commission
                    )
                    closed_trades.append(
                        Trade(
                            ticker=fill.ticker,
                            entry_date=open_t.entry_date,
                            entry_price=open_t.entry_price,
                            qty=open_t.qty,
                            side="long",
                            exit_date=fill_date,
                            exit_price=fill.price,
                            pnl=pnl,
                            fees=open_t.fees + fill.commission,
                        )
                    )
                    if excess > 0:
                        positions[fill.ticker] = _OpenPosition(qty=-excess, last_price=fill.price)
                        open_trades[fill.ticker] = _OpenTrade(
                            entry_date=fill_date,
                            entry_price=fill.price,
                            qty=-excess,
                            fees=Decimal("0"),
                        )
                    else:
                        del positions[fill.ticker]
    return cash


def _running_drawdown(equity_curve: list[EquityPoint], current_equity: Decimal) -> float:
    if not equity_curve:
        return 0.0
    running_max = max(p.equity for p in equity_curve)
    running_max = max(running_max, current_equity)
    if running_max == 0:
        return 0.0
    return float(current_equity / running_max - 1)


def _build_summary(
    *,
    initial_equity: Decimal,
    equity_curve: list[EquityPoint],
    trades: list[Trade],
) -> BacktestSummary:
    final = equity_curve[-1].equity if equity_curve else initial_equity
    avg_w, avg_l = avg_win_avg_loss(trades)
    total_fees = sum((t.fees for t in trades), start=Decimal("0"))
    return BacktestSummary(
        initial_equity=initial_equity,
        final_equity=final,
        total_return=total_return(equity_curve),
        annualized_return=annualized_return(equity_curve),
        sharpe=sharpe_ratio(equity_curve),
        sortino=sortino_ratio(equity_curve),
        calmar=calmar(equity_curve),
        max_drawdown=max_drawdown(equity_curve),
        max_drawdown_duration_days=max_drawdown_duration_days(equity_curve),
        win_rate=win_rate(trades),
        avg_win=avg_w,
        avg_loss=avg_l,
        avg_gross_exposure=avg_gross_exposure(equity_curve),
        turnover=turnover(trades=trades, curve=equity_curve),
        total_fees=total_fees,
    )


def _by_year(
    equity_curve: list[EquityPoint],
) -> dict[str, dict[str, float]]:
    """Per-year total return + drawdown breakdown."""
    if not equity_curve:
        return {}
    by_year_curves: dict[str, list[EquityPoint]] = {}
    for p in equity_curve:
        year = str(p.asof.year)
        by_year_curves.setdefault(year, []).append(p)
    result: dict[str, dict[str, float]] = {}
    for year, curve in by_year_curves.items():
        result[year] = {
            "total_return": total_return(curve),
            "max_drawdown": max_drawdown(curve),
            "sharpe": sharpe_ratio(curve),
        }
    return result


def _compute_config_hash(
    *,
    strategy: BaseStrategy,
    start: date,
    end: date,
    initial_equity: Decimal,
    slippage_bps: float,
    commission_per_share: Decimal,
) -> str:
    """SHA-256 of inputs that affect the result — stable across runs."""
    payload = {
        "strategy_name": strategy.name,
        "universe": list(strategy.universe),
        "lookback_bars": strategy.lookback_bars,
        "cadence": str(strategy.cadence),
        "risk": strategy.risk.model_dump(),
        "promotion_criteria": strategy.promotion_criteria.model_dump(),
        "start": start.isoformat(),
        "end": end.isoformat(),
        "initial_equity": str(initial_equity),
        "slippage_bps": slippage_bps,
        "commission_per_share": str(commission_per_share),
    }
    blob = json.dumps(payload, sort_keys=True).encode("utf-8")
    return hashlib.sha256(blob).hexdigest()
