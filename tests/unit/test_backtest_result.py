"""BacktestResult + supporting value objects.

These are the wire format for the `backtest_runs` table. Tests verify
shape (frozen, decimal-not-float for money), round-trip through
model_dump(mode='json') (which produces JSON-serializable primitives so
the JSONB columns store cleanly), and that the structure matches
spec sec 11.4."""

from datetime import date
from decimal import Decimal

import pytest
from pydantic import ValidationError

from tradingtool.services.backtest.result import (
    BacktestResult,
    BacktestSummary,
    EquityPoint,
    Trade,
)


def test_equity_point_is_frozen_and_uses_decimal_money() -> None:
    p = EquityPoint(
        asof=date(2025, 6, 2),
        equity=Decimal("10500.00"),
        cash=Decimal("500.00"),
        pnl_day=Decimal("50.00"),
        pnl_cum=Decimal("500.00"),
        drawdown=-0.01,
    )
    assert isinstance(p.equity, Decimal)
    with pytest.raises(ValidationError):
        p.equity = Decimal("9999")  # type: ignore[misc]


def test_trade_carries_entry_and_exit_with_optional_close() -> None:
    """A trade may be open at backtest end (no exit_date / exit_price)."""
    t_open = Trade(
        ticker="SPY",
        entry_date=date(2025, 1, 3),
        entry_price=Decimal("470.00"),
        qty=Decimal("10"),
        side="long",
        exit_date=None,
        exit_price=None,
        pnl=None,
        fees=Decimal("0"),
    )
    assert t_open.exit_date is None
    t_closed = Trade(
        ticker="SPY",
        entry_date=date(2025, 1, 3),
        entry_price=Decimal("470.00"),
        qty=Decimal("10"),
        side="long",
        exit_date=date(2025, 1, 10),
        exit_price=Decimal("480.00"),
        pnl=Decimal("100.00"),
        fees=Decimal("0"),
    )
    assert t_closed.pnl == Decimal("100.00")


def test_backtest_summary_field_names_match_spec() -> None:
    """Spec section 11.4 names exactly these summary fields."""
    s = BacktestSummary(
        initial_equity=Decimal("10000"),
        final_equity=Decimal("12000"),
        total_return=0.20,
        annualized_return=0.10,
        sharpe=1.2,
        sortino=1.8,
        calmar=0.7,
        max_drawdown=-0.15,
        max_drawdown_duration_days=60,
        win_rate=0.55,
        avg_win=0.04,
        avg_loss=-0.02,
        avg_gross_exposure=0.85,
        turnover=2.5,
        total_fees=Decimal("12.34"),
    )
    dumped = s.model_dump(mode="json")
    assert set(dumped) == {
        "initial_equity",
        "final_equity",
        "total_return",
        "annualized_return",
        "sharpe",
        "sortino",
        "calmar",
        "max_drawdown",
        "max_drawdown_duration_days",
        "win_rate",
        "avg_win",
        "avg_loss",
        "avg_gross_exposure",
        "turnover",
        "total_fees",
    }
    # JSON-serializable: Decimal → str, no Python-specific types.
    assert dumped["initial_equity"] == "10000"
    assert dumped["total_fees"] == "12.34"


def test_backtest_result_round_trips_through_json_dump() -> None:
    """The full result must survive model_dump(mode='json') → model_validate
    losslessly — that's what the persistence layer relies on."""
    result = BacktestResult(
        strategy_name="dual_momentum_weekly",
        start=date(2025, 1, 1),
        end=date(2025, 6, 30),
        initial_equity=Decimal("10000"),
        slippage_bps=5.0,
        commission_per_share=Decimal("0"),
        config_hash="abc123",
        equity_curve=[
            EquityPoint(
                asof=date(2025, 1, 3),
                equity=Decimal("10000"),
                cash=Decimal("10000"),
                pnl_day=Decimal("0"),
                pnl_cum=Decimal("0"),
                drawdown=0.0,
            ),
            EquityPoint(
                asof=date(2025, 1, 6),
                equity=Decimal("10050"),
                cash=Decimal("5000"),
                pnl_day=Decimal("50"),
                pnl_cum=Decimal("50"),
                drawdown=0.0,
            ),
        ],
        trades=[
            Trade(
                ticker="SPY",
                entry_date=date(2025, 1, 6),
                entry_price=Decimal("500"),
                qty=Decimal("10"),
                side="long",
                exit_date=None,
                exit_price=None,
                pnl=None,
                fees=Decimal("0"),
            )
        ],
        summary=BacktestSummary(
            initial_equity=Decimal("10000"),
            final_equity=Decimal("10050"),
            total_return=0.005,
            annualized_return=0.01,
            sharpe=1.5,
            sortino=2.0,
            calmar=0.6,
            max_drawdown=-0.02,
            max_drawdown_duration_days=10,
            win_rate=1.0,
            avg_win=0.005,
            avg_loss=0.0,
            avg_gross_exposure=0.5,
            turnover=1.0,
            total_fees=Decimal("0"),
        ),
        by_year={"2025": {"total_return": 0.005, "sharpe": 1.5}},
    )
    blob = result.model_dump(mode="json")
    parsed = BacktestResult.model_validate(blob)
    assert parsed == result


def test_backtest_result_is_frozen() -> None:
    result = BacktestResult(
        strategy_name="x",
        start=date(2025, 1, 1),
        end=date(2025, 1, 2),
        initial_equity=Decimal("100"),
        slippage_bps=5.0,
        commission_per_share=Decimal("0"),
        config_hash="x",
        equity_curve=[],
        trades=[],
        summary=BacktestSummary(
            initial_equity=Decimal("100"),
            final_equity=Decimal("100"),
            total_return=0.0,
            annualized_return=0.0,
            sharpe=0.0,
            sortino=0.0,
            calmar=0.0,
            max_drawdown=0.0,
            max_drawdown_duration_days=0,
            win_rate=0.0,
            avg_win=0.0,
            avg_loss=0.0,
            avg_gross_exposure=0.0,
            turnover=0.0,
            total_fees=Decimal("0"),
        ),
        by_year={},
    )
    with pytest.raises(ValidationError):
        result.strategy_name = "y"  # type: ignore[misc]
