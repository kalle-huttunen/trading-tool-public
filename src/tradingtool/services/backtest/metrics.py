"""Backtest summary metrics.

Pure functions of (equity_curve, trades). No I/O, no engine state.
Numerics use numpy for performance; the engine glues them to the
`BacktestSummary` dataclass.

Sharpe / Sortino assume daily returns and a 252-day trading year.
Degenerate cases (zero variance, no trades) return 0.0 rather than
NaN — callers don't want to special-case "infinite Sharpe".
"""

from __future__ import annotations

import math
from collections.abc import Sequence

import numpy as np

from tradingtool.services.backtest.result import EquityPoint, Trade

_TRADING_DAYS_PER_YEAR = 252


def _equity_array(curve: Sequence[EquityPoint]) -> np.ndarray:
    return np.array([float(p.equity) for p in curve], dtype=float)


def _daily_returns(curve: Sequence[EquityPoint]) -> np.ndarray:
    eq = _equity_array(curve)
    if len(eq) < 2:
        return np.array([], dtype=float)
    rets: np.ndarray = np.diff(eq) / eq[:-1]
    return rets


def total_return(curve: Sequence[EquityPoint]) -> float:
    if len(curve) < 2:
        return 0.0
    eq = _equity_array(curve)
    return float(eq[-1] / eq[0] - 1.0)


def annualized_return(curve: Sequence[EquityPoint]) -> float:
    if len(curve) < 2:
        return 0.0
    n_days = len(curve) - 1  # n_days of return between n+1 equity points
    tr = total_return(curve)
    if n_days <= 0:
        return 0.0
    return float((1.0 + tr) ** (_TRADING_DAYS_PER_YEAR / n_days) - 1.0)


def sharpe_ratio(curve: Sequence[EquityPoint]) -> float:
    """Annualized Sharpe; risk-free rate = 0."""
    rets = _daily_returns(curve)
    if len(rets) == 0:
        return 0.0
    std = float(np.std(rets))
    if std == 0.0:
        return 0.0
    mean = float(np.mean(rets))
    return mean / std * math.sqrt(_TRADING_DAYS_PER_YEAR)


def sortino_ratio(curve: Sequence[EquityPoint]) -> float:
    """Annualized Sortino; downside std uses only negative returns."""
    rets = _daily_returns(curve)
    if len(rets) == 0:
        return 0.0
    negatives = rets[rets < 0]
    if len(negatives) == 0:
        return 0.0
    downside_std = float(np.std(negatives))
    if downside_std == 0.0:
        return 0.0
    mean = float(np.mean(rets))
    return mean / downside_std * math.sqrt(_TRADING_DAYS_PER_YEAR)


def max_drawdown(curve: Sequence[EquityPoint]) -> float:
    if len(curve) < 2:
        return 0.0
    eq = _equity_array(curve)
    running_max = np.maximum.accumulate(eq)
    drawdown = (eq / running_max) - 1.0
    return float(drawdown.min())


def max_drawdown_duration_days(curve: Sequence[EquityPoint]) -> int:
    """Longest consecutive run of days strictly below the previous high."""
    if len(curve) < 2:
        return 0
    eq = _equity_array(curve)
    running_max = np.maximum.accumulate(eq)
    underwater = eq < running_max
    max_streak = 0
    current = 0
    for u in underwater:
        if u:
            current += 1
            max_streak = max(max_streak, current)
        else:
            current = 0
    return int(max_streak)


def calmar(curve: Sequence[EquityPoint]) -> float:
    mdd = max_drawdown(curve)
    if mdd == 0.0:
        return 0.0
    return annualized_return(curve) / abs(mdd)


def win_rate(trades: Sequence[Trade]) -> float:
    closed = [t for t in trades if t.pnl is not None]
    if not closed:
        return 0.0
    wins = sum(1 for t in closed if (t.pnl or 0) > 0)
    return wins / len(closed)


def avg_win_avg_loss(trades: Sequence[Trade]) -> tuple[float, float]:
    """Returns (avg_win_pct, avg_loss_pct) as fractional returns per trade.

    A trade's fractional return is `pnl / (entry_price * qty)`.
    """
    win_returns: list[float] = []
    loss_returns: list[float] = []
    for t in trades:
        if t.pnl is None or t.entry_price == 0 or t.qty == 0:
            continue
        notional = float(t.entry_price) * float(t.qty)
        if notional == 0:
            continue
        ret = float(t.pnl) / notional
        if ret > 0:
            win_returns.append(ret)
        elif ret < 0:
            loss_returns.append(ret)
    avg_win = float(np.mean(win_returns)) if win_returns else 0.0
    avg_loss = float(np.mean(loss_returns)) if loss_returns else 0.0
    return avg_win, avg_loss


def avg_gross_exposure(curve: Sequence[EquityPoint]) -> float:
    """Mean(invested_capital / equity) across the curve."""
    if not curve:
        return 0.0
    exposures: list[float] = []
    for p in curve:
        eq = float(p.equity)
        if eq == 0:
            continue
        invested = float(p.equity) - float(p.cash)
        exposures.append(invested / eq)
    if not exposures:
        return 0.0
    return float(np.mean(exposures))


def turnover(*, trades: Sequence[Trade], curve: Sequence[EquityPoint]) -> float:
    """Annualized turnover = total $ traded / mean equity / years."""
    if not trades or not curve:
        return 0.0
    mean_eq = float(np.mean(_equity_array(curve)))
    if mean_eq == 0:
        return 0.0
    total_notional = 0.0
    for t in trades:
        total_notional += float(t.entry_price) * float(t.qty)
        if t.exit_price is not None:
            total_notional += float(t.exit_price) * float(t.qty)
    n_days = max(len(curve) - 1, 1)
    years = n_days / _TRADING_DAYS_PER_YEAR
    if years == 0:
        return 0.0
    return total_notional / mean_eq / years
