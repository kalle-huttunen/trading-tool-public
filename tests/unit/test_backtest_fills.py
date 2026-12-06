"""simulate_fills — converts a list of orders + the next-day open prices
into a list of (fill_price, fill_qty, commission) tuples.

Slippage convention: applied to the mid (open price); positive bps means
the buyer pays MORE than open, the seller receives LESS than open.
"""

from decimal import Decimal

import pytest

from tradingtool.services.backtest.fills import simulate_fills


def test_buy_pays_above_open_with_positive_slippage() -> None:
    fills = simulate_fills(
        orders=[("SPY", "buy", Decimal("10"))],
        next_open_prices={"SPY": Decimal("500.00")},
        slippage_bps=10.0,  # 10 bps = 0.10%
        commission_per_share=Decimal("0"),
    )
    assert len(fills) == 1
    f = fills[0]
    # 500 * (1 + 0.001) = 500.50
    assert f.price == Decimal("500.50")
    assert f.qty == Decimal("10")
    assert f.side == "buy"
    assert f.commission == Decimal("0")


def test_sell_receives_below_open_with_positive_slippage() -> None:
    fills = simulate_fills(
        orders=[("SPY", "sell", Decimal("10"))],
        next_open_prices={"SPY": Decimal("500.00")},
        slippage_bps=10.0,
        commission_per_share=Decimal("0"),
    )
    assert fills[0].price == Decimal("499.50")  # 500 * (1 - 0.001)
    assert fills[0].side == "sell"


def test_zero_slippage_fills_at_open() -> None:
    fills = simulate_fills(
        orders=[("SPY", "buy", Decimal("10"))],
        next_open_prices={"SPY": Decimal("500.00")},
        slippage_bps=0.0,
        commission_per_share=Decimal("0"),
    )
    assert fills[0].price == Decimal("500.00")


def test_commission_multiplies_by_qty() -> None:
    fills = simulate_fills(
        orders=[("SPY", "buy", Decimal("10"))],
        next_open_prices={"SPY": Decimal("500.00")},
        slippage_bps=0.0,
        commission_per_share=Decimal("0.005"),
    )
    assert fills[0].commission == Decimal("0.050")


def test_zero_qty_order_is_skipped() -> None:
    """A signal whose target matches current position produces qty=0;
    the engine still passes it through simulate_fills, which must filter."""
    fills = simulate_fills(
        orders=[("SPY", "buy", Decimal("0"))],
        next_open_prices={"SPY": Decimal("500.00")},
        slippage_bps=10.0,
        commission_per_share=Decimal("0.005"),
    )
    assert fills == []


def test_missing_ticker_in_next_open_raises() -> None:
    """If we have an order for a ticker but no open price the next day
    (delisted? gap in market_data_daily?), fail loudly. Silently dropping
    would create unrealistic equity (the engine would think it cleanly exited)."""
    with pytest.raises(KeyError, match="QQQ"):
        simulate_fills(
            orders=[("QQQ", "buy", Decimal("5"))],
            next_open_prices={"SPY": Decimal("500.00")},
            slippage_bps=0.0,
            commission_per_share=Decimal("0"),
        )


def test_multiple_orders_produce_one_fill_each() -> None:
    fills = simulate_fills(
        orders=[
            ("SPY", "buy", Decimal("10")),
            ("QQQ", "sell", Decimal("5")),
        ],
        next_open_prices={"SPY": Decimal("500.00"), "QQQ": Decimal("450.00")},
        slippage_bps=10.0,
        commission_per_share=Decimal("0"),
    )
    assert len(fills) == 2
    by_ticker = {f.ticker: f for f in fills}
    assert by_ticker["SPY"].price == Decimal("500.50")
    assert by_ticker["QQQ"].price == Decimal("449.55")


def test_simulated_fill_is_frozen() -> None:
    from pydantic import ValidationError

    fills = simulate_fills(
        orders=[("SPY", "buy", Decimal("1"))],
        next_open_prices={"SPY": Decimal("500.00")},
        slippage_bps=0.0,
        commission_per_share=Decimal("0"),
    )
    f = fills[0]
    with pytest.raises(ValidationError):
        f.qty = Decimal("999")  # type: ignore[misc]
