"""Roundtrip tests: every model can be inserted, queried, and primary-key-fetched."""

from datetime import UTC, date, datetime
from decimal import Decimal

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from tradingtool.models import (
    Fill,
    Market,
    MarketDataDaily,
    Order,
    Position,
    Signal,
    Strategy,
    SystemSetting,
)


@pytest.mark.integration
@pytest.mark.asyncio
async def test_market_roundtrip(db_session: AsyncSession) -> None:
    m = Market(
        code="US",
        timezone="America/New_York",
        currency="USD",
        calendar="NYSE",
        broker_binding="alpaca",
    )
    db_session.add(m)
    await db_session.flush()
    fetched = await db_session.get(Market, "US")
    assert fetched is not None
    assert fetched.timezone == "America/New_York"


@pytest.mark.integration
@pytest.mark.asyncio
async def test_strategy_roundtrip_with_defaults(db_session: AsyncSession) -> None:
    db_session.add(
        Market(
            code="US",
            timezone="America/New_York",
            currency="USD",
            calendar="NYSE",
            broker_binding="alpaca",
        )
    )
    await db_session.flush()
    s = Strategy(name="dual_momentum_weekly", markets=["US"])
    db_session.add(s)
    await db_session.flush()
    fetched = await db_session.get(Strategy, "dual_momentum_weekly")
    assert fetched is not None
    assert fetched.mode == "paper"
    assert fetched.status == "enabled"
    assert fetched.capital_currency == "EUR"
    assert fetched.config == {}


@pytest.mark.integration
@pytest.mark.asyncio
async def test_signal_order_fill_chain(db_session: AsyncSession) -> None:
    db_session.add(
        Market(
            code="US",
            timezone="America/New_York",
            currency="USD",
            calendar="NYSE",
            broker_binding="alpaca",
        )
    )
    db_session.add(Strategy(name="s1", markets=["US"]))
    await db_session.flush()

    sig = Signal(
        strategy_name="s1",
        market_code="US",
        mode="paper",
        asof=date(2026, 5, 15),
        signal_type="target_weight",
        ticker="SPY",
        target=Decimal("0.5"),
        raw={"reason": "weekly rebalance"},
    )
    db_session.add(sig)

    order = Order(
        strategy_name="s1",
        market_code="US",
        mode="paper",
        ticker="SPY",
        side="buy",
        qty=Decimal("100"),
        order_type="market",
        status="open",
        broker_order_id="abc-123",
    )
    db_session.add(order)
    await db_session.flush()

    fill = Fill(
        order_id=order.id,
        qty=Decimal("100"),
        price=Decimal("420.50"),
        fee=Decimal("0"),
        currency="USD",
        filled_at=datetime(2026, 5, 16, 13, 30, tzinfo=UTC),
    )
    db_session.add(fill)
    await db_session.flush()
    assert fill.id is not None


@pytest.mark.integration
@pytest.mark.asyncio
async def test_position_composite_pk(db_session: AsyncSession) -> None:
    db_session.add(
        Market(
            code="US",
            timezone="America/New_York",
            currency="USD",
            calendar="NYSE",
            broker_binding="alpaca",
        )
    )
    db_session.add(Strategy(name="s2", markets=["US"]))
    await db_session.flush()

    p = Position(
        strategy_name="s2",
        market_code="US",
        mode="paper",
        ticker="SPY",
        qty=Decimal("100"),
        avg_cost=Decimal("420.50"),
        currency="USD",
    )
    db_session.add(p)
    await db_session.flush()
    fetched = await db_session.get(Position, ("s2", "US", "paper", "SPY"))
    assert fetched is not None
    assert fetched.qty == Decimal("100")


@pytest.mark.integration
@pytest.mark.asyncio
async def test_market_data_roundtrip(db_session: AsyncSession) -> None:
    db_session.add(
        Market(
            code="US",
            timezone="America/New_York",
            currency="USD",
            calendar="NYSE",
            broker_binding="alpaca",
        )
    )
    await db_session.flush()

    bar = MarketDataDaily(
        market_code="US",
        ticker="SPY",
        asof=date(2026, 5, 15),
        open=Decimal("420.0"),
        high=Decimal("422.5"),
        low=Decimal("419.0"),
        close=Decimal("421.75"),
        volume=50_000_000,
    )
    db_session.add(bar)
    await db_session.flush()
    fetched = await db_session.get(MarketDataDaily, ("US", "SPY", date(2026, 5, 15)))
    assert fetched is not None
    assert fetched.close == Decimal("421.75")
    assert fetched.split_coef == Decimal("1")


@pytest.mark.integration
@pytest.mark.asyncio
async def test_system_setting_roundtrip(db_session: AsyncSession) -> None:
    s = SystemSetting(
        key="max_live_strategies",
        value={"value": 5, "raised_at": "2026-05-15"},
        updated_by="kalle@example.com",
    )
    db_session.add(s)
    await db_session.flush()
    fetched = await db_session.get(SystemSetting, "max_live_strategies")
    assert fetched is not None
    assert fetched.value["value"] == 5
