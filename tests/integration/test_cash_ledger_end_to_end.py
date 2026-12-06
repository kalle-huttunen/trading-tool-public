"""End-to-end integration: onboard → poll fill → reconcile (no drift)."""

from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from scripts.onboard_strategies import onboard_strategies
from tradingtool.clients.brokers.base import BrokerFill
from tradingtool.models import Market, Order, Strategy
from tradingtool.services.scheduler.jobs.poll import _apply_fill
from tradingtool.services.scheduler.jobs.reconcile_cash import reconcile_cash

pytestmark = pytest.mark.integration


@pytest.mark.asyncio
async def test_onboard_fill_reconcile_no_drift(db_session: AsyncSession) -> None:
    """The full lifecycle: onboard a strategy with $10k, land a fill that
    deducts $2000.50, run reconciliation. Cash ledger and fills must agree."""
    # Seed market (Order.market_code FKs to Market.code)
    db_session.add(
        Market(
            code="US",
            timezone="America/New_York",
            currency="USD",
            calendar="XNYS",
            broker_binding="alpaca",
        )
    )
    await db_session.flush()

    # Step 1: onboard the strategy with $10k
    await onboard_strategies(
        session=db_session,
        capital=Decimal("10000"),
        strategy_filter=["dual_momentum_weekly"],
    )
    await db_session.flush()

    # Step 2: simulate broker filling a buy: 5 @ $400, $0.50 fee
    order = Order(
        strategy_name="dual_momentum_weekly",
        market_code="US",
        mode="paper",
        broker_order_id="e2e-001",
        ticker="SPY",
        side="buy",
        qty=Decimal("5"),
        order_type="market",
        status="open",
        submitted_at=datetime.now(UTC),
    )
    db_session.add(order)
    await db_session.flush()

    broker_fill = BrokerFill(
        broker_order_id="e2e-001",
        broker_fill_id="e2e-fill-001",
        ticker="SPY",
        side="buy",
        qty=Decimal("5"),
        price=Decimal("400"),
        fee=Decimal("0.50"),
        filled_at=datetime.now(UTC),
        currency="USD",
    )
    inserted = await _apply_fill(session=db_session, broker_fill=broker_fill, mode="paper")
    assert inserted is True

    # Step 3: verify the ledger
    row = (
        await db_session.execute(select(Strategy).where(Strategy.name == "dual_momentum_weekly"))
    ).scalar_one()
    # 10000 − (5 × 400 + 0.50) = 7999.50
    assert row.cash_balance == Decimal("7999.50")

    # Step 4: reconcile — no drift
    result = await reconcile_cash(db_session)
    assert result.discrepancies == [], (
        f"Onboarded strategy + one fill should reconcile cleanly. Got: {result.discrepancies}"
    )
