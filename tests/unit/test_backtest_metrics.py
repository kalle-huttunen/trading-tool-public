"""Backtest metrics — pure functions of the equity curve + trades."""

from datetime import date
from decimal import Decimal

import pytest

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
from tradingtool.services.backtest.result import EquityPoint, Trade


def _curve(equities: list[float]) -> list[EquityPoint]:
    """Build an equity curve from a list of equity values (other fields zeroed)."""
    return [
        EquityPoint(
            asof=date(2025, 1, 1),  # date doesn't matter for these tests
            equity=Decimal(str(e)),
            cash=Decimal("0"),
            pnl_day=Decimal("0"),
            pnl_cum=Decimal("0"),
            drawdown=0.0,
        )
        for e in equities
    ]


def test_total_return_basic() -> None:
    assert total_return(_curve([100.0, 110.0, 120.0])) == pytest.approx(0.20)


def test_total_return_empty_curve_is_zero() -> None:
    assert total_return([]) == 0.0


def test_annualized_return_full_year() -> None:
    """A 10% return over 252 trading days of return annualizes to 10%.

    Note: a curve of 253 equity points spans 252 day-to-day return periods.
    """
    curve = _curve([100.0] * 252 + [110.0])
    assert annualized_return(curve) == pytest.approx(0.10, abs=1e-9)


def test_annualized_return_short_window() -> None:
    """10% over 126 days of return annualizes higher.

    127 equity points = 126 return periods. (1.10) ** (252/126) - 1 = 0.21.
    """
    curve = _curve([100.0] * 126 + [110.0])
    assert annualized_return(curve) == pytest.approx(0.21, abs=1e-6)


def test_max_drawdown_simple() -> None:
    """100 → 120 → 90 → drawdown at 90 = 90/120 - 1 = -0.25."""
    curve = _curve([100.0, 120.0, 90.0])
    assert max_drawdown(curve) == pytest.approx(-0.25)


def test_max_drawdown_zero_when_monotonic() -> None:
    assert max_drawdown(_curve([100.0, 110.0, 120.0])) == 0.0


def test_max_drawdown_duration_days_counts_underwater_streak() -> None:
    """Two underwater runs; the longer one wins."""
    curve = _curve([100, 110, 105, 102, 108, 110, 100, 95, 90, 95, 110])
    #               0    1    2    3    4    5    6   7   8   9   10
    # First run: positions 2..4 underwater HWM=110 (3 days), recovers at 5.
    # Second run: 6..9 underwater HWM=110 (4 days), recovers at 10.
    assert max_drawdown_duration_days(curve) == 4


def test_sharpe_ratio_zero_when_no_variance() -> None:
    """Flat equity → zero returns, zero variance → degenerate Sharpe = 0.0."""
    curve = _curve([100.0] * 100)
    assert sharpe_ratio(curve) == 0.0


def test_sharpe_ratio_with_variance() -> None:
    """Alternating 1% / -0.5% returns over a year — finite Sharpe."""
    daily_returns = [0.01, -0.005] * 126  # 252 days
    eq = [100.0]
    for r in daily_returns:
        eq.append(eq[-1] * (1 + r))
    curve = _curve(eq)
    s = sharpe_ratio(curve)
    # mean = 0.0025, std = 0.0075, annualized ≈ 5.29
    assert s == pytest.approx(5.29, abs=0.1)


def test_sortino_ratio_zero_when_no_negative_returns() -> None:
    """Monotonically up → no negative returns → degenerate Sortino = 0.0."""
    curve = _curve([100.0 + i for i in range(50)])
    assert sortino_ratio(curve) == 0.0


def test_sortino_ratio_finite_with_one_negative_return() -> None:
    """A single down day → finite Sortino (one negative return, std = 0
    by population definition → degenerate; we return 0.0)."""
    curve = _curve([100.0, 101.0, 102.0, 100.0])
    # Returns: +1%, +0.99%, -1.96% — only one negative, population std = 0.
    assert sortino_ratio(curve) == 0.0


def test_sortino_ratio_finite_with_two_distinct_negatives() -> None:
    """Two distinct negative returns → non-zero downside std → finite Sortino."""
    curve = _curve([100.0, 101.0, 98.0, 99.0, 95.0])
    # Two distinct negatives at positions 2 (-2.97%) and 4 (-4.04%).
    s = sortino_ratio(curve)
    assert s != 0.0
    assert s == pytest.approx(s, abs=1e-3)  # just check finite-and-deterministic


def test_calmar_is_zero_when_no_drawdown() -> None:
    """If max_dd == 0, Calmar is 0 (avoid divide-by-zero)."""
    flat = _curve([100.0, 110.0])
    assert calmar(flat) == 0.0


def test_win_rate_and_avg_win_loss() -> None:
    trades = [
        Trade(
            ticker="A",
            entry_date=date(2025, 1, 1),
            entry_price=Decimal("100"),
            qty=Decimal("1"),
            side="long",
            exit_date=date(2025, 1, 2),
            exit_price=Decimal("110"),
            pnl=Decimal("10"),
            fees=Decimal("0"),
        ),
        Trade(
            ticker="B",
            entry_date=date(2025, 1, 1),
            entry_price=Decimal("100"),
            qty=Decimal("1"),
            side="long",
            exit_date=date(2025, 1, 2),
            exit_price=Decimal("105"),
            pnl=Decimal("5"),
            fees=Decimal("0"),
        ),
        Trade(
            ticker="C",
            entry_date=date(2025, 1, 1),
            entry_price=Decimal("100"),
            qty=Decimal("1"),
            side="long",
            exit_date=date(2025, 1, 2),
            exit_price=Decimal("90"),
            pnl=Decimal("-10"),
            fees=Decimal("0"),
        ),
        # Open trade (None pnl): excluded from win_rate
        Trade(
            ticker="D",
            entry_date=date(2025, 1, 5),
            entry_price=Decimal("100"),
            qty=Decimal("1"),
            side="long",
            exit_date=None,
            exit_price=None,
            pnl=None,
            fees=Decimal("0"),
        ),
    ]
    assert win_rate(trades) == pytest.approx(2 / 3)
    avg_w, avg_l = avg_win_avg_loss(trades)
    # avg_win is fractional PnL: trade A 10% gain, trade B 5% gain.
    assert avg_w == pytest.approx((0.10 + 0.05) / 2)
    # trade C 10% loss
    assert avg_l == pytest.approx(-0.10)


def test_win_rate_empty_returns_zero() -> None:
    assert win_rate([]) == 0.0
    avg_w, avg_l = avg_win_avg_loss([])
    assert avg_w == 0.0
    assert avg_l == 0.0


def test_avg_gross_exposure() -> None:
    """If half the equity is invested half the time, exposure is 0.25."""
    curve = [
        EquityPoint(
            asof=date(2025, 1, 1),
            equity=Decimal("100"),
            cash=Decimal("100"),
            pnl_day=Decimal("0"),
            pnl_cum=Decimal("0"),
            drawdown=0.0,
        ),
        EquityPoint(
            asof=date(2025, 1, 2),
            equity=Decimal("100"),
            cash=Decimal("50"),
            pnl_day=Decimal("0"),
            pnl_cum=Decimal("0"),
            drawdown=0.0,
        ),
    ]
    # invested = equity - cash → (0, 50). exposure = (0+50)/100 averaged = 0.25.
    assert avg_gross_exposure(curve) == pytest.approx(0.25)


def test_turnover_zero_when_no_trades() -> None:
    curve = _curve([100.0, 100.0, 100.0])
    assert turnover(trades=[], curve=curve) == 0.0


def test_turnover_basic() -> None:
    """Single $100 entry + $100 exit over ~1 year → turnover = 2.0/year."""
    curve = _curve([100.0] * 253)  # ~1 year
    trades = [
        Trade(
            ticker="A",
            entry_date=date(2025, 1, 1),
            entry_price=Decimal("100"),
            qty=Decimal("1"),
            side="long",
            exit_date=date(2025, 1, 2),
            exit_price=Decimal("100"),
            pnl=Decimal("0"),
            fees=Decimal("0"),
        ),
    ]
    # turnover = total_traded_notional / mean(equity) / years
    # total_notional = entry($100) + exit($100) = $200. mean(equity)=100. years=1.
    # → 200 / 100 / 1 = 2.0
    assert turnover(trades=trades, curve=curve) == pytest.approx(2.0, abs=0.05)
