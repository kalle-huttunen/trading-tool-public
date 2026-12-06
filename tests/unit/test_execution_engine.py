"""_compute_equity — unit tests for the equity computation helper."""

from decimal import Decimal

import pytest

from tradingtool.services.execution_engine import _compute_equity


def test_compute_equity_raises_on_zero_capital() -> None:
    """A strategy with cash=0 must not silently use $10k.

    Before Task 11, _compute_equity fell back to Decimal("10000") when
    cash == 0. That masked the "this strategy isn't initialized" state.
    Now it must raise so callers discover misconfiguration immediately.
    """
    with pytest.raises(ValueError, match="strategy_not_initialized"):
        _compute_equity(
            cash=Decimal("0"),
            positions={},
            sizing_prices={},
        )


def test_compute_equity_with_cash_only() -> None:
    """No positions: equity equals cash."""
    result = _compute_equity(
        cash=Decimal("10000"),
        positions={},
        sizing_prices={},
    )
    assert result == Decimal("10000")


def test_compute_equity_marks_positions_to_market() -> None:
    """Cash + mark-to-market positions are summed correctly."""
    result = _compute_equity(
        cash=Decimal("5000"),
        positions={"SPY": Decimal("10"), "QQQ": Decimal("5")},
        sizing_prices={"SPY": Decimal("400"), "QQQ": Decimal("300")},
    )
    # 5000 + (10 * 400) + (5 * 300) = 5000 + 4000 + 1500 = 10500
    assert result == Decimal("10500")
