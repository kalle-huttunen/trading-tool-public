"""Unit tests for market_universe_service pure helpers.

These tests don't touch Postgres. Tests that need a session live in
tests/integration/test_universe_api.py (Task 10) and
tests/integration/test_seed_from_strategies.py (Task 8).
"""

from __future__ import annotations

import pytest

from tradingtool.services.market_universe_service import (
    _validate_ticker_format,
)


@pytest.mark.parametrize(
    "ticker",
    ["SPY", "QQQ", "BRK.A", "GOOGL", "F"],  # 1-10 chars, allowed shapes
)
def test_validate_ticker_format_accepts_valid(ticker: str) -> None:
    _validate_ticker_format(ticker)  # no exception


@pytest.mark.parametrize(
    ("ticker", "reason"),
    [
        ("", "empty"),
        ("spy", "lowercase"),
        ("SPY ", "trailing whitespace"),
        (" SPY", "leading whitespace"),
        ("SPY!", "punctuation"),
        ("VERYLONGTICKER", "too long"),
        ("S/P", "slash"),
    ],
)
def test_validate_ticker_format_rejects_invalid(ticker: str, reason: str) -> None:
    with pytest.raises(ValueError, match="ticker_invalid_format"):
        _validate_ticker_format(ticker)
