"""System-wide kill switch — aggregate live drawdown auto-halt."""

import pytest

from tradingtool.services.system_kill_switch import (
    compute_aggregate_live_drawdown,
)


def test_aggregate_drawdown_zero_when_no_history() -> None:
    result = compute_aggregate_live_drawdown(equity_series=[])
    assert result == 0.0


def test_aggregate_drawdown_zero_when_at_high() -> None:
    result = compute_aggregate_live_drawdown(equity_series=[10000.0, 10500.0, 11000.0])
    assert result == 0.0


def test_aggregate_drawdown_negative_when_below_peak() -> None:
    """100 → 120 → 90 → drawdown at 90 = 90/120 - 1 = -0.25."""
    result = compute_aggregate_live_drawdown(equity_series=[100.0, 120.0, 90.0])
    assert result == pytest.approx(-0.25)
