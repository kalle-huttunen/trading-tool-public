"""poll_open_orders_job — reconcile broker fills into fills + positions + orders status."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any, Literal

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from tradingtool.clients.brokers.base import (
    BrokerAccount,
    BrokerFill,
    BrokerOrderStatus,
    BrokerPosition,
)
from tradingtool.models import (
    Fill as FillRow,
)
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
from tradingtool.services.scheduler.jobs.poll import poll_open_orders_job


@dataclass
class _FakeBroker:
    name: str = "fake"
    mode: Literal["paper", "live"] = "paper"
    fills_to_return: list[BrokerFill] = field(default_factory=list)
    last_since: datetime | None = None

    async def get_fills_since(self, since: datetime) -> list[BrokerFill]:
        self.last_since = since
        return list(self.fills_to_return)

    async def close(self) -> None:
        return None

    async def is_market_open(self) -> bool:
        return True

    async def submit_order(self, *args: Any, **kwargs: Any) -> str:
        raise NotImplementedError

    async def cancel_order(self, *args: Any, **kwargs: Any) -> None:
        raise NotImplementedError

    async def get_order(self, *args: Any, **kwargs: Any) -> BrokerOrderStatus:
        raise NotImplementedError

    async def get_account(self) -> BrokerAccount:
        raise NotImplementedError

    async def list_positions(self) -> list[BrokerPosition]:
        raise NotImplementedError

    async def historical_bars(self, *args: Any, **kwargs: Any) -> list[Any]:
        raise NotImplementedError


async def _seed_open_order(
    db_session: AsyncSession,
    *,
    broker_order_id: str = "alpaca-1",
    ticker: str = "SPY",
    qty: str = "10",
) -> OrderRow:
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
            name="test_strategy",
            markets=["US"],
            mode="paper",
            status="enabled",
            capital_allocated=Decimal("0"),
            capital_currency="EUR",
            config={},
            promotion_criteria={},
        )
    )
    # Flush parents BEFORE adding the child (which has FKs to both).
    await db_session.flush()
    order = OrderRow(
        strategy_name="test_strategy",
        market_code="US",
        mode="paper",
        broker_order_id=broker_order_id,
        ticker=ticker,
        side="buy",
        qty=Decimal(qty),
        order_type="market",
        status="open",
        submitted_at=datetime(2025, 7, 4, 13, 30, tzinfo=UTC),
    )
    db_session.add(order)
    await db_session.flush()
    return order


@pytest.mark.integration
async def test_full_fill_marks_order_filled_and_writes_position(
    db_session: AsyncSession,
) -> None:
    order = await _seed_open_order(db_session, broker_order_id="alpaca-1", qty="10")
    order_id = order.id  # capture before any expire_all() in the test
    broker = _FakeBroker(
        fills_to_return=[
            BrokerFill(
                broker_order_id="alpaca-1",
                broker_fill_id="fill-1",
                ticker="SPY",
                side="buy",
                qty=Decimal("10"),
                price=Decimal("500.00"),
                fee=Decimal("0"),
                currency="USD",
                filled_at=datetime(2025, 7, 4, 13, 30, 5, tzinfo=UTC),
            )
        ],
    )
    await poll_open_orders_job(
        session=db_session,
        broker_factory=lambda mode: broker,  # type: ignore[arg-type,return-value]
    )
    await db_session.flush()

    fill_rows = (await db_session.execute(select(FillRow))).scalars().all()
    assert len(fill_rows) == 1
    assert fill_rows[0].qty == Decimal("10.000000")
    assert fill_rows[0].price == Decimal("500.000000")

    pos_rows = (await db_session.execute(select(PositionRow))).scalars().all()
    assert len(pos_rows) == 1
    assert pos_rows[0].ticker == "SPY"
    assert pos_rows[0].qty == Decimal("10.000000")
    assert pos_rows[0].avg_cost == Decimal("500.000000")

    db_session.expire_all()
    updated = (
        await db_session.execute(select(OrderRow).where(OrderRow.id == order_id))
    ).scalar_one()
    assert updated.status == "filled"
    assert updated.filled_at is not None


@pytest.mark.integration
async def test_partial_fill_marks_order_partial(db_session: AsyncSession) -> None:
    order = await _seed_open_order(db_session, broker_order_id="alpaca-1", qty="10")
    order_id = order.id  # capture before any expire_all() in the test
    broker = _FakeBroker(
        fills_to_return=[
            BrokerFill(
                broker_order_id="alpaca-1",
                broker_fill_id="fill-1",
                ticker="SPY",
                side="buy",
                qty=Decimal("4"),
                price=Decimal("500.00"),
                fee=Decimal("0"),
                currency="USD",
                filled_at=datetime(2025, 7, 4, 13, 30, 5, tzinfo=UTC),
            )
        ],
    )
    await poll_open_orders_job(
        session=db_session,
        broker_factory=lambda mode: broker,  # type: ignore[arg-type,return-value]
    )
    await db_session.flush()
    db_session.expire_all()
    updated = (
        await db_session.execute(select(OrderRow).where(OrderRow.id == order_id))
    ).scalar_one()
    assert updated.status == "partial"


@pytest.mark.integration
async def test_dedup_via_filled_at(db_session: AsyncSession) -> None:
    """Re-running the poll with the same broker fill must not double-write."""
    await _seed_open_order(db_session, broker_order_id="alpaca-1", qty="10")
    fills = [
        BrokerFill(
            broker_order_id="alpaca-1",
            broker_fill_id="fill-1",
            ticker="SPY",
            side="buy",
            qty=Decimal("5"),
            price=Decimal("500"),
            fee=Decimal("0"),
            currency="USD",
            filled_at=datetime(2025, 7, 4, 13, 30, 5, tzinfo=UTC),
        ),
    ]
    broker = _FakeBroker(fills_to_return=fills)
    await poll_open_orders_job(
        session=db_session,
        broker_factory=lambda mode: broker,  # type: ignore[arg-type,return-value]
    )
    broker.fills_to_return = list(fills)
    await poll_open_orders_job(
        session=db_session,
        broker_factory=lambda mode: broker,  # type: ignore[arg-type,return-value]
    )
    await db_session.flush()
    fill_rows = (await db_session.execute(select(FillRow))).scalars().all()
    assert len(fill_rows) == 1


@pytest.mark.integration
async def test_unknown_broker_order_id_is_skipped(db_session: AsyncSession) -> None:
    """A fill for a broker_order_id we don't have a row for is logged and skipped."""
    await _seed_open_order(db_session, broker_order_id="alpaca-known", qty="10")
    broker = _FakeBroker(
        fills_to_return=[
            BrokerFill(
                broker_order_id="alpaca-UNKNOWN",
                broker_fill_id="fill-1",
                ticker="SPY",
                side="buy",
                qty=Decimal("5"),
                price=Decimal("500"),
                fee=Decimal("0"),
                currency="USD",
                filled_at=datetime(2025, 7, 4, 13, 30, 5, tzinfo=UTC),
            )
        ],
    )
    await poll_open_orders_job(
        session=db_session,
        broker_factory=lambda mode: broker,  # type: ignore[arg-type,return-value]
    )
    await db_session.flush()
    fill_rows = (await db_session.execute(select(FillRow))).scalars().all()
    assert fill_rows == []
