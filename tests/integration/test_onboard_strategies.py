"""Integration tests for the onboard_strategies CLI helper."""

from __future__ import annotations

from decimal import Decimal

import pytest
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from scripts.onboard_strategies import onboard_strategies  # async entrypoint
from tradingtool.models import Strategy

pytestmark = pytest.mark.integration


@pytest.mark.asyncio
async def test_onboard_paper_strategy_with_capital_flag(
    db_session: AsyncSession,
) -> None:
    """Onboarding with --capital seeds capital_allocated AND cash_balance."""
    # Assumes dual_momentum_weekly is registered in the strategy registry
    await onboard_strategies(
        session=db_session,
        capital=Decimal("12345"),
        strategy_filter=["dual_momentum_weekly"],
    )

    row = (
        await db_session.execute(select(Strategy).where(Strategy.name == "dual_momentum_weekly"))
    ).scalar_one()
    assert row.capital_allocated == Decimal("12345")
    assert row.cash_balance == Decimal("12345")


@pytest.mark.asyncio
async def test_onboard_idempotent_with_existing_cash(
    db_session: AsyncSession,
) -> None:
    """Re-running onboarding does not reset cash_balance if a strategy
    has already traded (cash_balance != capital_allocated)."""
    await onboard_strategies(
        session=db_session,
        capital=Decimal("10000"),
        strategy_filter=["dual_momentum_weekly"],
    )
    # Simulate a fill drift
    await db_session.execute(
        update(Strategy)
        .where(Strategy.name == "dual_momentum_weekly")
        .values(cash_balance=Decimal("9500"))
    )
    await db_session.flush()

    # Re-run onboarding
    await onboard_strategies(
        session=db_session,
        capital=Decimal("10000"),
        strategy_filter=["dual_momentum_weekly"],
    )

    row = (
        await db_session.execute(select(Strategy).where(Strategy.name == "dual_momentum_weekly"))
    ).scalar_one()
    assert row.cash_balance == Decimal("9500"), "cash already initialized; do not reset"


@pytest.mark.asyncio
async def test_onboard_does_not_change_capital_for_already_trading_strategy(
    db_session: AsyncSession,
) -> None:
    """Re-running --capital with a DIFFERENT value on a trading strategy
    must NOT change capital_allocated either. The whole row is frozen
    once the strategy has non-zero cash."""
    # First onboard with capital=10000
    await onboard_strategies(
        session=db_session,
        capital=Decimal("10000"),
        strategy_filter=["dual_momentum_weekly"],
    )
    # Simulate trading: cash drifts to 8500
    await db_session.execute(
        update(Strategy)
        .where(Strategy.name == "dual_momentum_weekly")
        .values(cash_balance=Decimal("8500"))
    )
    await db_session.flush()

    # Re-run with a DIFFERENT capital
    await onboard_strategies(
        session=db_session,
        capital=Decimal("99999"),
        strategy_filter=["dual_momentum_weekly"],
    )
    await db_session.flush()

    row = (
        await db_session.execute(select(Strategy).where(Strategy.name == "dual_momentum_weekly"))
    ).scalar_one()
    # Both fields must be preserved (not overwritten by the new --capital)
    assert row.capital_allocated == Decimal("10000"), (
        "capital_allocated must be frozen after initial onboarding; use "
        "promotion to change live capital"
    )
    assert row.cash_balance == Decimal("8500"), (
        "cash_balance must reflect actual trading state, not the --capital flag"
    )
