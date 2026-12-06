"""Integration tests for the DB-side cash ledger ops."""

from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from tradingtool.models import Strategy
from tradingtool.services import cash_ledger_service as cls

pytestmark = pytest.mark.integration


async def _seed_strategy(
    session: AsyncSession,
    *,
    name: str,
    mode: str,
    capital_allocated: Decimal,
    cash_balance: Decimal,
    cash_anchor_at: datetime | None = None,
) -> None:
    """Insert a strategy row directly (bypassing onboarding scripts).

    cash_anchor_at defaults to None (mirrors a strategy that was rowed
    in via raw INSERT without going through initialize_cash). Tests that
    want a fully-initialized strategy should pass datetime.now(timezone.utc).
    """
    session.add(
        Strategy(
            name=name,
            markets=["US"],
            mode=mode,
            status="enabled",
            capital_allocated=capital_allocated,
            capital_currency="USD",
            cash_balance=cash_balance,
            cash_anchor_at=cash_anchor_at,
            config={},
            promotion_criteria={},
        )
    )
    await session.flush()


@pytest.mark.asyncio
async def test_apply_fill_buy_decreases_balance(
    db_session: AsyncSession,
) -> None:
    await _seed_strategy(
        db_session,
        name="cl_test_buy",
        mode="paper",
        capital_allocated=Decimal("10000"),
        cash_balance=Decimal("10000"),
    )
    new_balance = await cls.apply_fill_to_cash(
        db_session,
        strategy_name="cl_test_buy",
        side="buy",
        qty=Decimal("10"),
        price=Decimal("100"),
        fee=Decimal("1.50"),
    )
    assert new_balance == Decimal("8998.50")
    # Confirm persisted (no commit needed — same session)
    row = (
        await db_session.execute(select(Strategy).where(Strategy.name == "cl_test_buy"))
    ).scalar_one()
    assert row.cash_balance == Decimal("8998.50")


@pytest.mark.asyncio
async def test_apply_fill_sell_increases_balance(
    db_session: AsyncSession,
) -> None:
    await _seed_strategy(
        db_session,
        name="cl_test_sell",
        mode="paper",
        capital_allocated=Decimal("10000"),
        cash_balance=Decimal("5000"),
    )
    new_balance = await cls.apply_fill_to_cash(
        db_session,
        strategy_name="cl_test_sell",
        side="sell",
        qty=Decimal("10"),
        price=Decimal("100"),
        fee=Decimal("1.50"),
    )
    assert new_balance == Decimal("5998.50")


@pytest.mark.asyncio
async def test_apply_fill_unknown_strategy_raises(
    db_session: AsyncSession,
) -> None:
    with pytest.raises(ValueError, match="strategy_not_found"):
        await cls.apply_fill_to_cash(
            db_session,
            strategy_name="does_not_exist",
            side="buy",
            qty=Decimal("1"),
            price=Decimal("1"),
            fee=Decimal("0"),
        )


@pytest.mark.asyncio
async def test_initialize_cash_sets_balance_and_anchor_when_zero(
    db_session: AsyncSession,
) -> None:
    await _seed_strategy(
        db_session,
        name="cl_test_init",
        mode="paper",
        capital_allocated=Decimal("25000"),
        cash_balance=Decimal("0"),
        cash_anchor_at=None,
    )
    bal = await cls.initialize_cash(
        db_session,
        strategy_name="cl_test_init",
        capital=Decimal("25000"),
    )
    assert bal == Decimal("25000")
    row = (
        await db_session.execute(select(Strategy).where(Strategy.name == "cl_test_init"))
    ).scalar_one()
    assert row.cash_balance == Decimal("25000")
    assert row.cash_anchor_at is not None, "initialize_cash must set the anchor"


@pytest.mark.asyncio
async def test_initialize_cash_is_idempotent_when_non_zero(
    db_session: AsyncSession,
) -> None:
    """Second initialize on a non-zero balance is a no-op (cash AND anchor)."""
    original_anchor = datetime(2025, 1, 1, tzinfo=UTC)
    await _seed_strategy(
        db_session,
        name="cl_test_idem",
        mode="paper",
        capital_allocated=Decimal("10000"),
        cash_balance=Decimal("8500"),
        cash_anchor_at=original_anchor,
    )
    bal = await cls.initialize_cash(
        db_session,
        strategy_name="cl_test_idem",
        capital=Decimal("10000"),
    )
    assert bal == Decimal("8500"), "non-zero cash should not be re-initialized"
    row = (
        await db_session.execute(select(Strategy).where(Strategy.name == "cl_test_idem"))
    ).scalar_one()
    assert row.cash_anchor_at == original_anchor, "anchor must not move on a no-op"


@pytest.mark.asyncio
async def test_reset_cash_anchor_always_writes(
    db_session: AsyncSession,
) -> None:
    """Promotion replaces a non-zero paper cash with new live capital."""
    original_anchor = datetime(2025, 1, 1, tzinfo=UTC)
    await _seed_strategy(
        db_session,
        name="cl_test_reset",
        mode="paper",
        capital_allocated=Decimal("10000"),
        cash_balance=Decimal("8500"),
        cash_anchor_at=original_anchor,
    )
    bal = await cls.reset_cash_anchor(
        db_session,
        strategy_name="cl_test_reset",
        capital=Decimal("20000"),
    )
    assert bal == Decimal("20000")
    row = (
        await db_session.execute(select(Strategy).where(Strategy.name == "cl_test_reset"))
    ).scalar_one()
    assert row.cash_balance == Decimal("20000")
    assert row.cash_anchor_at is not None
    assert row.cash_anchor_at > original_anchor, "anchor must move forward"


@pytest.mark.asyncio
async def test_reset_cash_anchor_unknown_strategy_raises(
    db_session: AsyncSession,
) -> None:
    with pytest.raises(ValueError, match="strategy_not_found"):
        await cls.reset_cash_anchor(db_session, strategy_name="ghost", capital=Decimal("1"))


@pytest.mark.asyncio
async def test_get_cash_balance_unknown_strategy_raises(
    db_session: AsyncSession,
) -> None:
    with pytest.raises(ValueError, match="strategy_not_found"):
        await cls.get_cash_balance(db_session, strategy_name="ghost")
