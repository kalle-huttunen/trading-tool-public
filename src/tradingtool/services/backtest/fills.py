"""Backtest fill simulation.

Orders submitted on `asof` (after close) execute at `asof+1` open
(spec section 11.3). Slippage is applied adverse to the trade direction.
Commission is per-share, multiplied by absolute quantity. Zero-qty
orders are filtered (a signal that matches the current position).

Out of scope for v1: partial fills, market-impact models, hard-to-borrow.
"""

from __future__ import annotations

from collections.abc import Iterable
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict


class SimulatedFill(BaseModel):
    """One executed fill from the backtest's fill simulator."""

    model_config = ConfigDict(frozen=True)

    ticker: str
    side: Literal["buy", "sell"]
    qty: Decimal
    price: Decimal
    commission: Decimal


def simulate_fills(
    *,
    orders: Iterable[tuple[str, Literal["buy", "sell"], Decimal]],
    next_open_prices: dict[str, Decimal],
    slippage_bps: float,
    commission_per_share: Decimal,
) -> list[SimulatedFill]:
    """Convert orders to fills using the next-day open as the mid.

    Args:
        orders: iterable of (ticker, side, qty). qty is always positive;
                `side` encodes direction. qty=0 is silently skipped.
        next_open_prices: ticker → next-day open price.
        slippage_bps: basis points of adverse slippage (10 bps = 0.1%).
        commission_per_share: $/share, multiplied by qty.

    Returns: one `SimulatedFill` per non-zero order.

    Raises:
        KeyError: an order has no corresponding next-day open price.
    """
    fills: list[SimulatedFill] = []
    slippage_fraction = Decimal(str(slippage_bps)) / Decimal("10000")
    for ticker, side, qty in orders:
        if qty == 0:
            continue
        if ticker not in next_open_prices:
            raise KeyError(
                f"no next-day open for {ticker!r}; available: {sorted(next_open_prices)}"
            )
        mid = next_open_prices[ticker]
        # Buys pay more, sells receive less. Convention: positive slippage_bps
        # means the trader's adverse side; the broker / market makes the spread.
        if side == "buy":
            price = mid * (Decimal("1") + slippage_fraction)
        else:
            price = mid * (Decimal("1") - slippage_fraction)
        fills.append(
            SimulatedFill(
                ticker=ticker,
                side=side,
                qty=qty,
                price=price,
                commission=commission_per_share * qty,
            )
        )
    return fills
