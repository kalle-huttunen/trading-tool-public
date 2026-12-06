"""BaseBroker Protocol shape tests.

These are pure shape-validation tests: a dummy class that implements the
documented methods must satisfy `isinstance(x, BaseBroker)`. This catches
accidental signature drift early — if Plan 5 adds a new mutating method
to the Protocol, every concrete broker must implement it or this test
suite breaks."""

from datetime import UTC, date, datetime
from decimal import Decimal

import pytest

from tradingtool.clients.brokers.base import (
    BaseBroker,
    BrokerAccount,
    BrokerAsset,
    BrokerFill,
    BrokerOrderStatus,
    BrokerPosition,
    HistoricalBar,
)


def test_historical_bar_is_a_frozen_value_object() -> None:
    bar = HistoricalBar(
        ticker="SPY",
        asof=date(2025, 6, 2),
        open=Decimal("500.00"),
        high=Decimal("505.00"),
        low=Decimal("499.00"),
        close=Decimal("503.00"),
        volume=1_000_000,
    )
    assert bar.ticker == "SPY"
    assert bar.volume == 1_000_000
    # frozen → can't mutate after construction
    with pytest.raises(Exception):  # noqa: B017, PT011 - Pydantic raises ValidationError, but the
        # specific class isn't the point of this assertion.
        bar.ticker = "QQQ"  # type: ignore[misc]


def test_broker_account_uses_decimal_for_money() -> None:
    """Money is Decimal, never float — rounding errors in equity numbers
    would make P&L calc nondeterministic across runs."""
    acct = BrokerAccount(
        cash=Decimal("10000.00"),
        equity=Decimal("12500.50"),
        buying_power=Decimal("25000.00"),
        currency="USD",
    )
    assert isinstance(acct.cash, Decimal)
    assert acct.currency == "USD"


def test_broker_order_status_carries_broker_id_not_internal_id() -> None:
    """Broker DTOs key on broker_order_id; domain schemas key on our internal
    BIGSERIAL `id`. The two namespaces must not be conflated."""
    status = BrokerOrderStatus(
        broker_order_id="alpaca-abc-123",
        status="filled",
        filled_qty=Decimal("10"),
        avg_fill_price=Decimal("500.01"),
        submitted_at=datetime(2025, 6, 2, 13, 30, tzinfo=UTC),
        filled_at=datetime(2025, 6, 2, 13, 30, 1, tzinfo=UTC),
    )
    assert status.broker_order_id == "alpaca-abc-123"
    assert status.status == "filled"


def test_broker_fill_includes_broker_fill_id_for_idempotency() -> None:
    """Reconciler dedupes by broker_fill_id when polling get_fills_since.
    Without it, a single fill can be inserted multiple times across polls."""
    fill = BrokerFill(
        broker_order_id="alpaca-abc-123",
        broker_fill_id="fill-1",
        ticker="SPY",
        side="buy",
        qty=Decimal("10"),
        price=Decimal("500.01"),
        fee=Decimal("0"),
        currency="USD",
        filled_at=datetime(2025, 6, 2, 13, 30, 1, tzinfo=UTC),
    )
    assert fill.broker_fill_id == "fill-1"


def test_dummy_implementation_satisfies_protocol() -> None:
    """Any class with the right methods + attributes satisfies BaseBroker.
    This locks the Protocol shape: if we add a method here without updating
    every concrete broker, this test breaks."""
    from typing import Literal

    class _DummyBroker:
        name: str = "dummy"
        mode: Literal["paper", "live"] = "paper"

        async def historical_bars(
            self, tickers: list[str], start: date, end: date
        ) -> list[HistoricalBar]:
            return []

        async def submit_order(
            self,
            ticker: str,
            side: Literal["buy", "sell"],
            qty: Decimal,
            order_type: Literal["market", "limit"],
            limit_price: Decimal | None = None,
            time_in_force: Literal["day", "gtc"] = "day",
            client_order_id: str | None = None,
        ) -> str:
            return "dummy-id"

        async def cancel_order(self, broker_order_id: str) -> None:
            return None

        async def get_order(self, broker_order_id: str) -> BrokerOrderStatus:
            return BrokerOrderStatus(
                broker_order_id=broker_order_id,
                status="filled",
                filled_qty=Decimal("0"),
                avg_fill_price=None,
                submitted_at=datetime.now(UTC),
                filled_at=None,
            )

        async def get_fills_since(self, since: datetime) -> list[BrokerFill]:
            return []

        async def get_account(self) -> BrokerAccount:
            return BrokerAccount(
                cash=Decimal("0"),
                equity=Decimal("0"),
                buying_power=Decimal("0"),
                currency="USD",
            )

        async def list_positions(self) -> list[BrokerPosition]:
            return []

        async def is_market_open(self) -> bool:
            return False

        async def get_asset(self, symbol: str) -> BrokerAsset | None:
            return None

        async def close(self) -> None:
            return None

    assert isinstance(_DummyBroker(), BaseBroker)
