"""Unit tests for the pure cash-delta helper.

Buy decreases cash by (qty × price + fee). Sell increases cash by
(qty × price − fee). Fee is always deducted regardless of side.
"""

from __future__ import annotations

from decimal import Decimal

import pytest

from tradingtool.services.cash_ledger_service import compute_fill_cash_delta


def test_buy_decreases_cash_by_notional_plus_fee() -> None:
    delta = compute_fill_cash_delta(
        side="buy",
        qty=Decimal("10"),
        price=Decimal("100"),
        fee=Decimal("1.50"),
    )
    assert delta == Decimal("-1001.50")


def test_sell_increases_cash_by_notional_minus_fee() -> None:
    delta = compute_fill_cash_delta(
        side="sell",
        qty=Decimal("10"),
        price=Decimal("100"),
        fee=Decimal("1.50"),
    )
    assert delta == Decimal("998.50")


def test_zero_fee_buy() -> None:
    delta = compute_fill_cash_delta(
        side="buy", qty=Decimal("5"), price=Decimal("50"), fee=Decimal("0")
    )
    assert delta == Decimal("-250")


def test_zero_fee_sell() -> None:
    delta = compute_fill_cash_delta(
        side="sell", qty=Decimal("5"), price=Decimal("50"), fee=Decimal("0")
    )
    assert delta == Decimal("250")


def test_fractional_qty_buy() -> None:
    delta = compute_fill_cash_delta(
        side="buy",
        qty=Decimal("0.5"),
        price=Decimal("123.45"),
        fee=Decimal("0.01"),
    )
    assert delta == Decimal("-61.735")


def test_unknown_side_raises() -> None:
    with pytest.raises(ValueError, match="side must be 'buy' or 'sell'"):
        compute_fill_cash_delta(
            side="short",  # type: ignore[arg-type]
            qty=Decimal("1"),
            price=Decimal("1"),
            fee=Decimal("0"),
        )
