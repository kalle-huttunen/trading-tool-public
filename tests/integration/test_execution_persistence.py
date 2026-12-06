"""Execution-engine persistence helpers — DB round-trips."""

from datetime import UTC, date, datetime
from decimal import Decimal

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from tradingtool.models import (
    Market,
    Strategy,
)
from tradingtool.models import (
    Order as OrderRow,
)
from tradingtool.models import (
    Position as PositionRow,
)
from tradingtool.models import (
    Signal as SignalRow,
)
from tradingtool.schemas import Exit, Order, TargetWeight
from tradingtool.services.execution_engine import (
    count_live_strategies,
    load_current_positions,
    load_strategy_row,
    persist_orders,
    persist_signals,
    update_order_status,
)


async def _seed_market_and_strategy(
    db_session: AsyncSession,
    *,
    name: str = "test_strategy",
    mode: str = "paper",
    status: str = "enabled",
) -> None:
    existing = (
        await db_session.execute(select(Market).where(Market.code == "US"))
    ).scalar_one_or_none()
    if existing is None:
        db_session.add(
            Market(
                code="US",
                timezone="America/New_York",
                currency="USD",
                calendar="NYSE",
                broker_binding="alpaca",
            )
        )
    db_session.add(
        Strategy(
            name=name,
            markets=["US"],
            mode=mode,
            status=status,
            capital_allocated=Decimal("0"),
            capital_currency="EUR",
            config={},
            promotion_criteria={},
        )
    )
    await db_session.flush()


@pytest.mark.integration
async def test_persist_signals_writes_rows(db_session: AsyncSession) -> None:
    await _seed_market_and_strategy(db_session)
    await persist_signals(
        session=db_session,
        signals=[
            TargetWeight(ticker="SPY", weight=0.5),
            Exit(ticker="QQQ"),
        ],
        strategy_name="test_strategy",
        market_code="US",
        mode="paper",
        asof=date(2025, 7, 4),
    )
    await db_session.flush()
    rows = (
        (
            await db_session.execute(
                select(SignalRow).where(SignalRow.strategy_name == "test_strategy")
            )
        )
        .scalars()
        .all()
    )
    assert len(rows) == 2
    by_ticker = {r.ticker: r for r in rows}
    assert by_ticker["SPY"].signal_type == "target_weight"
    assert by_ticker["SPY"].target == Decimal("0.500000")
    assert by_ticker["QQQ"].signal_type == "exit"
    assert by_ticker["QQQ"].target is None


@pytest.mark.integration
async def test_persist_orders_writes_rows_and_returns_ids(
    db_session: AsyncSession,
) -> None:
    await _seed_market_and_strategy(db_session)
    domain_orders = [
        Order(
            strategy_name="test_strategy",
            market_code="US",
            mode="paper",
            ticker="SPY",
            side="buy",
            qty=Decimal("10"),
            order_type="market",
            status="submitting",
        ),
        Order(
            strategy_name="test_strategy",
            market_code="US",
            mode="paper",
            ticker="QQQ",
            side="buy",
            qty=Decimal("5"),
            order_type="market",
            status="rejected",
            rejection_reason="risk_position_cap",
        ),
    ]
    persisted = await persist_orders(session=db_session, orders=domain_orders)
    assert len(persisted) == 2
    assert all(o.id is not None for o in persisted)
    by_ticker = {o.ticker: o for o in persisted}
    assert by_ticker["SPY"].status == "submitting"
    assert by_ticker["QQQ"].status == "rejected"
    assert by_ticker["QQQ"].rejection_reason == "risk_position_cap"


@pytest.mark.integration
async def test_update_order_status_marks_open_with_broker_id(
    db_session: AsyncSession,
) -> None:
    await _seed_market_and_strategy(db_session)
    [order] = await persist_orders(
        session=db_session,
        orders=[
            Order(
                strategy_name="test_strategy",
                market_code="US",
                mode="paper",
                ticker="SPY",
                side="buy",
                qty=Decimal("10"),
                order_type="market",
                status="submitting",
            )
        ],
    )
    assert order.id is not None
    await update_order_status(
        session=db_session,
        order_id=order.id,
        status="open",
        broker_order_id="alpaca-abc-1",
        submitted_at=datetime(2025, 7, 4, 13, 30, tzinfo=UTC),
    )
    await db_session.flush()
    db_session.expire_all()
    row = (await db_session.execute(select(OrderRow).where(OrderRow.id == order.id))).scalar_one()
    assert row.status == "open"
    assert row.broker_order_id == "alpaca-abc-1"
    assert row.submitted_at == datetime(2025, 7, 4, 13, 30, tzinfo=UTC)


@pytest.mark.integration
async def test_update_order_status_marks_failed_with_reason(
    db_session: AsyncSession,
) -> None:
    await _seed_market_and_strategy(db_session)
    [order] = await persist_orders(
        session=db_session,
        orders=[
            Order(
                strategy_name="test_strategy",
                market_code="US",
                mode="paper",
                ticker="SPY",
                side="buy",
                qty=Decimal("10"),
                order_type="market",
                status="submitting",
            )
        ],
    )
    assert order.id is not None
    await update_order_status(
        session=db_session,
        order_id=order.id,
        status="failed",
        rejection_reason="broker_timeout",
    )
    await db_session.flush()
    db_session.expire_all()
    row = (await db_session.execute(select(OrderRow).where(OrderRow.id == order.id))).scalar_one()
    assert row.status == "failed"
    assert row.rejection_reason == "broker_timeout"


@pytest.mark.integration
async def test_load_current_positions_returns_dict(db_session: AsyncSession) -> None:
    await _seed_market_and_strategy(db_session)
    db_session.add(
        PositionRow(
            strategy_name="test_strategy",
            market_code="US",
            mode="paper",
            ticker="SPY",
            qty=Decimal("10"),
            avg_cost=Decimal("100"),
            currency="USD",
        )
    )
    db_session.add(
        PositionRow(
            strategy_name="test_strategy",
            market_code="US",
            mode="paper",
            ticker="QQQ",
            qty=Decimal("5"),
            avg_cost=Decimal("200"),
            currency="USD",
        )
    )
    await db_session.flush()
    positions = await load_current_positions(
        session=db_session,
        strategy_name="test_strategy",
        market_code="US",
        mode="paper",
    )
    assert positions == {"SPY": Decimal("10"), "QQQ": Decimal("5")}


@pytest.mark.integration
async def test_load_strategy_row_returns_row(db_session: AsyncSession) -> None:
    await _seed_market_and_strategy(db_session, mode="paper", status="enabled")
    row = await load_strategy_row(session=db_session, strategy_name="test_strategy")
    assert row is not None
    assert row.mode == "paper"
    assert row.status == "enabled"


@pytest.mark.integration
async def test_load_strategy_row_returns_none_for_unknown(
    db_session: AsyncSession,
) -> None:
    row = await load_strategy_row(session=db_session, strategy_name="nonexistent")
    assert row is None


@pytest.mark.integration
async def test_count_live_strategies(db_session: AsyncSession) -> None:
    await _seed_market_and_strategy(db_session, name="s_paper", mode="paper")
    await _seed_market_and_strategy(db_session, name="s_live_1", mode="live")
    await _seed_market_and_strategy(db_session, name="s_live_2", mode="live")
    n = await count_live_strategies(session=db_session)
    assert n == 2
