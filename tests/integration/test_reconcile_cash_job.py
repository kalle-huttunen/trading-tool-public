"""Integration test: reconcile_cash detects ledger drift."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from tradingtool.models import Fill, Market, Order, Strategy
from tradingtool.services.scheduler.jobs.reconcile_cash import reconcile_cash

pytestmark = pytest.mark.integration


async def _seed_strategy(
    db_session: AsyncSession,
    *,
    name: str,
    capital: Decimal,
    cash_balance: Decimal,
    cash_anchor_at: datetime | None,
) -> Strategy:
    db_session.add(
        Market(
            code="US",
            timezone="America/New_York",
            currency="USD",
            calendar="XNYS",
            broker_binding="alpaca",
        )
    )
    strategy = Strategy(
        name=name,
        markets=["US"],
        mode="paper",
        status="enabled",
        capital_allocated=capital,
        capital_currency="USD",
        cash_balance=cash_balance,
        cash_anchor_at=cash_anchor_at,
        config={},
        promotion_criteria={},
    )
    db_session.add(strategy)
    await db_session.flush()
    return strategy


async def _seed_fill(
    db_session: AsyncSession,
    *,
    strategy_name: str,
    side: str,
    qty: Decimal,
    price: Decimal,
    fee: Decimal,
    filled_at: datetime,
) -> None:
    """Seed Order → Fill (parents before child to satisfy FKs)."""
    order = Order(
        strategy_name=strategy_name,
        market_code="US",
        mode="paper",
        ticker="SPY",
        side=side,
        qty=qty,
        order_type="market",
        status="filled",
        submitted_at=filled_at,
        filled_at=filled_at,
    )
    db_session.add(order)
    await db_session.flush()

    fill = Fill(
        order_id=order.id,
        qty=qty,
        price=price,
        fee=fee,
        currency="USD",
        filled_at=filled_at,
    )
    db_session.add(fill)
    await db_session.flush()


@pytest.mark.asyncio
async def test_reconcile_passes_when_ledger_matches_fills(
    db_session: AsyncSession,
) -> None:
    """No alarm when cash_balance == capital + Σ(fill effects).

    capital=10000, one buy fill: 10 SPY @ 100 fee=0 → delta=-1000.
    expected = 10000 - 1000 = 9000. cash_balance=9000. No drift.
    """
    anchor = datetime.now(UTC) - timedelta(days=1)
    await _seed_strategy(
        db_session,
        name="reconcile_clean",
        capital=Decimal("10000"),
        cash_balance=Decimal("9000"),
        cash_anchor_at=anchor,
    )
    await _seed_fill(
        db_session,
        strategy_name="reconcile_clean",
        side="buy",
        qty=Decimal("10"),
        price=Decimal("100"),
        fee=Decimal("0"),
        filled_at=anchor + timedelta(seconds=1),
    )

    result = await reconcile_cash(db_session)
    assert result.discrepancies == []


@pytest.mark.asyncio
async def test_reconcile_alarms_on_ledger_drift(
    db_session: AsyncSession,
) -> None:
    """Alarm fires when cash_balance is out of sync with the fills table.

    capital=10000, fills total -500 (buy 5 SPY @ 100 fee=0).
    expected = 10000 - 500 = 9500. cash_balance=8000. drift = 8000 - 9500 = -1500.
    """
    anchor = datetime.now(UTC) - timedelta(days=1)
    await _seed_strategy(
        db_session,
        name="reconcile_drifted",
        capital=Decimal("10000"),
        cash_balance=Decimal("8000"),
        cash_anchor_at=anchor,
    )
    await _seed_fill(
        db_session,
        strategy_name="reconcile_drifted",
        side="buy",
        qty=Decimal("5"),
        price=Decimal("100"),
        fee=Decimal("0"),
        filled_at=anchor + timedelta(seconds=1),
    )

    result = await reconcile_cash(db_session)
    assert len(result.discrepancies) == 1
    d = result.discrepancies[0]
    assert d.strategy_name == "reconcile_drifted"
    assert d.expected == Decimal("9500")
    assert d.actual == Decimal("8000")
    assert d.drift == Decimal("-1500")


@pytest.mark.asyncio
async def test_reconcile_skips_uninitialized_strategy(
    db_session: AsyncSession,
) -> None:
    """Strategies with cash_anchor_at=NULL are skipped entirely.

    They're not yet onboarded — the execution engine also refuses to
    operate them, so there's nothing to reconcile.
    """
    await _seed_strategy(
        db_session,
        name="reconcile_uninit",
        capital=Decimal("10000"),
        cash_balance=Decimal("0"),
        cash_anchor_at=None,
    )

    result = await reconcile_cash(db_session)
    assert result.discrepancies == []


@pytest.mark.asyncio
async def test_reconcile_ignores_fills_before_anchor(
    db_session: AsyncSession,
) -> None:
    """Fills before cash_anchor_at are excluded from the sum.

    capital=10000, anchor=now. One fill BEFORE anchor (should be ignored).
    expected = 10000 + 0 = 10000. cash_balance=10000. No drift.
    """
    anchor = datetime.now(UTC)
    await _seed_strategy(
        db_session,
        name="reconcile_pre_anchor",
        capital=Decimal("10000"),
        cash_balance=Decimal("10000"),
        cash_anchor_at=anchor,
    )
    # Fill is 5 seconds before the anchor → excluded
    await _seed_fill(
        db_session,
        strategy_name="reconcile_pre_anchor",
        side="buy",
        qty=Decimal("10"),
        price=Decimal("100"),
        fee=Decimal("0"),
        filled_at=anchor - timedelta(seconds=5),
    )

    result = await reconcile_cash(db_session)
    assert result.discrepancies == []
