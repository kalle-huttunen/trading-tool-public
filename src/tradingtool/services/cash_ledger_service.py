"""Per-strategy cash ledger.

Cash lives on the strategies row as cash_balance. Every fill mutates it
atomically (apply_fill_to_cash, see below). Risk pre-trade checks and
the EOD snapshot read it instead of deriving cash from cost basis.

This module exports:
- compute_fill_cash_delta — pure: how much cash changes for one fill
- initialize_cash         — DB: idempotent seed (writes iff cash_balance == 0)
- reset_cash_anchor       — DB: always-writes seed (used by promotion)
- apply_fill_to_cash      — DB: atomic UPDATE for a single fill
- get_cash_balance        — DB: read current cash
"""

from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal
from typing import Any, Literal

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from tradingtool.models import Strategy

FillSide = Literal["buy", "sell"]


def compute_fill_cash_delta(
    *,
    side: FillSide,
    qty: Decimal,
    price: Decimal,
    fee: Decimal,
) -> Decimal:
    """Return the cash delta for a single fill.

    Buys decrease cash by (qty * price + fee). Sells increase cash by
    (qty * price - fee). Fee is always deducted (operator pays fees
    regardless of side).
    """
    notional = qty * price
    if side == "buy":
        return -(notional + fee)
    if side == "sell":
        return notional - fee
    raise ValueError(f"side must be 'buy' or 'sell', got {side!r}")


async def apply_fill_to_cash(
    session: AsyncSession,
    *,
    strategy_name: str,
    side: FillSide,
    qty: Decimal,
    price: Decimal,
    fee: Decimal,
) -> Decimal:
    """Atomically update cash_balance for one fill. Returns the new balance.

    Caller owns the transaction boundary. Typically called from inside the
    same session that inserts the fills row (see scheduler/jobs/poll.py).
    """
    delta = compute_fill_cash_delta(side=side, qty=qty, price=price, fee=fee)
    result = await session.execute(
        update(Strategy)
        .where(Strategy.name == strategy_name)
        .values(cash_balance=Strategy.cash_balance + delta)
        .returning(Strategy.cash_balance)
    )
    row: Any = result.first()
    if row is None:
        raise ValueError(f"strategy_not_found: {strategy_name}")
    return Decimal(row[0])


async def get_cash_balance(
    session: AsyncSession,
    *,
    strategy_name: str,
) -> Decimal:
    """Read current cash_balance."""
    result = await session.execute(
        select(Strategy.cash_balance).where(Strategy.name == strategy_name)
    )
    row: Any = result.first()
    if row is None:
        raise ValueError(f"strategy_not_found: {strategy_name}")
    return Decimal(row[0])


async def initialize_cash(
    session: AsyncSession,
    *,
    strategy_name: str,
    capital: Decimal,
) -> Decimal:
    """Idempotent seed: set cash_balance := capital, cash_anchor_at := now()
    iff cash_balance is currently 0.

    Used by paper onboarding and paper-twin spawn — places where the
    strategy row was just inserted with the default cash_balance=0 and
    we want to record the moment cash started tracking. Re-running
    against an already-initialized strategy is a no-op.
    """
    result = await session.execute(
        update(Strategy)
        .where(Strategy.name == strategy_name)
        .where(Strategy.cash_balance == Decimal("0"))
        .values(
            cash_balance=capital,
            cash_anchor_at=datetime.now(UTC),
        )
        .returning(Strategy.cash_balance)
    )
    row: Any = result.first()
    if row is not None:
        return Decimal(row[0])
    # Either strategy doesn't exist OR cash already non-zero — disambiguate
    return await get_cash_balance(session, strategy_name=strategy_name)


async def reset_cash_anchor(
    session: AsyncSession,
    *,
    strategy_name: str,
    capital: Decimal,
) -> Decimal:
    """Always-writes seed: set cash_balance := capital, cash_anchor_at := now().

    Used by promotion (paper→live) where the previous paper cash must
    be discarded and a new anchor recorded for reconciliation. NOT
    idempotent — every call moves the anchor forward.
    """
    result = await session.execute(
        update(Strategy)
        .where(Strategy.name == strategy_name)
        .values(
            cash_balance=capital,
            cash_anchor_at=datetime.now(UTC),
        )
        .returning(Strategy.cash_balance)
    )
    row: Any = result.first()
    if row is None:
        raise ValueError(f"strategy_not_found: {strategy_name}")
    return Decimal(row[0])
