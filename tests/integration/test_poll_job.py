"""Integration tests: poll job mutates cash_balance on each new fill.

These tests call _apply_fill directly (not via poll_open_orders_job) so
we can assert on the cash delta without involving the broker stub.
"""

from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from tradingtool.clients.brokers.base import BrokerFill
from tradingtool.models import Market, Order, Position, Strategy
from tradingtool.services.scheduler.jobs.poll import _apply_fill

pytestmark = pytest.mark.integration


async def _seed(
    db_session: AsyncSession,
    *,
    strategy_name: str,
    cash_balance: Decimal,
    broker_order_id: str,
    side: str = "buy",
) -> Order:
    """Seed Market → Strategy → Order (parents before child to satisfy FKs)."""
    db_session.add(
        Market(
            code="US",
            timezone="America/New_York",
            currency="USD",
            calendar="XNYS",
            broker_binding="alpaca",
        )
    )
    db_session.add(
        Strategy(
            name=strategy_name,
            markets=["US"],
            mode="paper",
            status="enabled",
            capital_allocated=Decimal("10000"),
            capital_currency="USD",
            cash_balance=cash_balance,
            config={},
            promotion_criteria={},
        )
    )
    await db_session.flush()
    order = Order(
        strategy_name=strategy_name,
        market_code="US",
        mode="paper",
        broker_order_id=broker_order_id,
        ticker="SPY",
        side=side,
        qty=Decimal("5"),
        order_type="market",
        status="open",
        submitted_at=datetime.now(UTC),
    )
    db_session.add(order)
    await db_session.flush()
    return order


@pytest.mark.asyncio
async def test_apply_fill_decrements_cash(db_session: AsyncSession) -> None:
    """A buy fill landing via _apply_fill atomically reduces cash_balance."""
    await _seed(
        db_session,
        strategy_name="poll_cash_buy",
        cash_balance=Decimal("10000"),
        broker_order_id="b-buy-001",
        side="buy",
    )

    broker_fill = BrokerFill(
        broker_order_id="b-buy-001",
        broker_fill_id="bf-buy-001",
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

    row = (
        await db_session.execute(select(Strategy).where(Strategy.name == "poll_cash_buy"))
    ).scalar_one()
    # 10000 − (5 × 400 + 0.50) = 7999.50
    assert row.cash_balance == Decimal("7999.50")


@pytest.mark.asyncio
async def test_apply_fill_sell_increments_cash(db_session: AsyncSession) -> None:
    """A sell fill landing via _apply_fill atomically increases cash_balance."""
    await _seed(
        db_session,
        strategy_name="poll_cash_sell",
        cash_balance=Decimal("5000"),
        broker_order_id="b-sell-001",
        side="sell",
    )

    broker_fill = BrokerFill(
        broker_order_id="b-sell-001",
        broker_fill_id="bf-sell-001",
        ticker="SPY",
        side="sell",
        qty=Decimal("5"),
        price=Decimal("400"),
        fee=Decimal("0.50"),
        filled_at=datetime.now(UTC),
        currency="USD",
    )
    inserted = await _apply_fill(session=db_session, broker_fill=broker_fill, mode="paper")
    assert inserted is True

    row = (
        await db_session.execute(select(Strategy).where(Strategy.name == "poll_cash_sell"))
    ).scalar_one()
    # 5000 + (5 × 400 − 0.50) = 6999.50
    assert row.cash_balance == Decimal("6999.50")


@pytest.mark.asyncio
async def test_apply_fill_dedup_does_not_double_debit(db_session: AsyncSession) -> None:
    """A second call with the same broker_fill_id does not move cash again."""
    await _seed(
        db_session,
        strategy_name="poll_cash_dedup",
        cash_balance=Decimal("10000"),
        broker_order_id="b-dedup-001",
        side="buy",
    )

    broker_fill = BrokerFill(
        broker_order_id="b-dedup-001",
        broker_fill_id="bf-dedup-001",
        ticker="SPY",
        side="buy",
        qty=Decimal("5"),
        price=Decimal("400"),
        fee=Decimal("0.50"),
        filled_at=datetime.now(UTC),
        currency="USD",
    )

    first = await _apply_fill(session=db_session, broker_fill=broker_fill, mode="paper")
    assert first is True

    second = await _apply_fill(session=db_session, broker_fill=broker_fill, mode="paper")
    assert second is False  # dedup: fill_id already exists

    row = (
        await db_session.execute(select(Strategy).where(Strategy.name == "poll_cash_dedup"))
    ).scalar_one()
    # Cash should have moved exactly once: 10000 − 2000.50 = 7999.50
    assert row.cash_balance == Decimal("7999.50")


@pytest.mark.asyncio
async def test_partial_fills_keep_position_market_value_in_sync(
    db_session: AsyncSession,
) -> None:
    """When a broker order fills in multiple chunks, every fill must keep
    `positions.market_value` and `last_price` in sync with `qty`.

    Regression: the original `_update_position` only wrote market_value on
    the INSERT path. Subsequent partial fills updated qty but left
    market_value frozen at the FIRST fill's qty*price, so a 12-share
    position would display as 4 shares' worth of value on the strategy
    card. Symptom seen first on sector_rotation_monthly (XLE 12 / XLC 6 /
    XLK 4 — each one's market_value off by an integer factor)."""
    await _seed(
        db_session,
        strategy_name="poll_partial_fill",
        cash_balance=Decimal("10000"),
        broker_order_id="b-partial-001",
        side="buy",
    )

    first_fill = BrokerFill(
        broker_order_id="b-partial-001",
        broker_fill_id="bf-partial-001",
        ticker="SPY",
        side="buy",
        qty=Decimal("4"),
        price=Decimal("100"),
        fee=Decimal("0"),
        filled_at=datetime.now(UTC),
        currency="USD",
    )
    second_fill = BrokerFill(
        broker_order_id="b-partial-001",
        broker_fill_id="bf-partial-002",
        ticker="SPY",
        side="buy",
        qty=Decimal("8"),
        price=Decimal("100"),
        fee=Decimal("0"),
        filled_at=datetime.now(UTC),
        currency="USD",
    )
    assert await _apply_fill(session=db_session, broker_fill=first_fill, mode="paper") is True
    assert await _apply_fill(session=db_session, broker_fill=second_fill, mode="paper") is True

    pos = (
        await db_session.execute(
            select(Position).where(Position.strategy_name == "poll_partial_fill")
        )
    ).scalar_one()
    assert pos.qty == Decimal("12")
    assert pos.last_price == Decimal("100")
    # qty * last_price, not first-fill-qty * price.
    assert pos.market_value == Decimal("1200")
