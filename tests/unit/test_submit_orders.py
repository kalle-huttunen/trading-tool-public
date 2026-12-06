"""submit_orders — broker submission + pre-trade gate + persistence.

Tests use a hand-coded `_FakeBroker` (not Alpaca-backed). The DB integration
is exercised by Task 7's orchestrator test."""

from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from typing import Any, Literal

import pytest

from tradingtool.clients.exceptions import (
    BrokerUnavailable,
)
from tradingtool.clients.exceptions import (
    OrderRejected as BrokerOrderRejected,
)
from tradingtool.schemas import Order
from tradingtool.services.execution_engine import (
    PreTradeContext,
    submit_orders,
)
from tradingtool.settings import Settings


@dataclass
class _FakeBroker:
    """Minimal BaseBroker double — only the methods submit_orders calls."""

    name: str = "fake"
    mode: Literal["paper", "live"] = "paper"
    market_open: bool = True
    submit_responses: list[Any] = field(default_factory=list)
    submitted: list[dict[str, Any]] = field(default_factory=list)

    async def is_market_open(self) -> bool:
        return self.market_open

    async def submit_order(self, **kwargs: Any) -> str:
        self.submitted.append(kwargs)
        if not self.submit_responses:
            return "broker-default-id"
        response = self.submit_responses.pop(0)
        if isinstance(response, Exception):
            raise response
        return response


def _ctx(*, strategy_status: str = "enabled", mode: str = "paper") -> PreTradeContext:
    return PreTradeContext(
        strategy_name="x",
        strategy_mode=mode,  # type: ignore[arg-type]
        strategy_status=strategy_status,  # type: ignore[arg-type]
        live_strategy_count=0,
    )


def _settings() -> Settings:
    return Settings(
        postgres_user="u",
        postgres_password="p",
        postgres_db="db",
    )


def _build_order(
    *,
    id: int = 1,
    status: str = "submitting",
    ticker: str = "SPY",
    side: str = "buy",
    qty: str = "10",
    rejection_reason: str | None = None,
) -> Order:
    return Order(
        id=id,
        strategy_name="x",
        market_code="US",
        mode="paper",
        ticker=ticker,
        side=side,  # type: ignore[arg-type]
        qty=Decimal(qty),
        order_type="market",
        status=status,  # type: ignore[arg-type]
        rejection_reason=rejection_reason,
    )


class _NullSession:
    """Stand-in session — update_order_status is monkeypatched away."""


@pytest.fixture
def captured_updates(monkeypatch: pytest.MonkeyPatch) -> list[dict[str, Any]]:
    captured: list[dict[str, Any]] = []

    async def fake_update(
        *,
        session: Any,
        order_id: int,
        status: str,
        broker_order_id: str | None = None,
        rejection_reason: str | None = None,
        submitted_at: datetime | None = None,
        filled_at: datetime | None = None,
    ) -> None:
        captured.append(
            {
                "order_id": order_id,
                "status": status,
                "broker_order_id": broker_order_id,
                "rejection_reason": rejection_reason,
                "submitted_at": submitted_at,
                "filled_at": filled_at,
            }
        )

    from tradingtool.services import execution_engine

    monkeypatch.setattr(execution_engine, "update_order_status", fake_update)
    return captured


async def test_already_rejected_order_skipped(
    captured_updates: list[dict[str, Any]],
) -> None:
    from datetime import date

    broker = _FakeBroker()
    result = await submit_orders(
        orders=[_build_order(id=10, status="rejected", rejection_reason="risk_position_cap")],
        broker=broker,  # type: ignore[arg-type]
        session=_NullSession(),  # type: ignore[arg-type]
        ctx=_ctx(),
        settings=_settings(),
        asof=date(2025, 7, 4),
    )
    assert broker.submitted == []
    assert captured_updates == []
    assert len(result) == 1
    assert result[0].status == "rejected"


async def test_pre_trade_gate_failure_marks_all_remaining_orders_rejected(
    captured_updates: list[dict[str, Any]],
) -> None:
    from datetime import date

    broker = _FakeBroker()
    orders = [
        _build_order(id=1, ticker="SPY"),
        _build_order(id=2, ticker="QQQ"),
    ]
    result = await submit_orders(
        orders=orders,
        broker=broker,  # type: ignore[arg-type]
        session=_NullSession(),  # type: ignore[arg-type]
        ctx=_ctx(strategy_status="halted"),
        settings=_settings(),
        asof=date(2025, 7, 4),
    )
    assert broker.submitted == []
    assert len(captured_updates) == 2
    assert {u["order_id"] for u in captured_updates} == {1, 2}
    assert all(u["status"] == "rejected" for u in captured_updates)
    assert all(u["rejection_reason"] == "gate_strategy_halted" for u in captured_updates)
    for o in result:
        assert o.status == "rejected"


async def test_successful_submission_updates_status_to_open(
    captured_updates: list[dict[str, Any]],
) -> None:
    from datetime import date

    broker = _FakeBroker(submit_responses=["alpaca-1"])
    [order] = [_build_order(id=42, ticker="SPY", side="buy", qty="10")]
    result = await submit_orders(
        orders=[order],
        broker=broker,  # type: ignore[arg-type]
        session=_NullSession(),  # type: ignore[arg-type]
        ctx=_ctx(),
        settings=_settings(),
        asof=date(2025, 7, 4),
    )
    assert len(broker.submitted) == 1
    submitted_kwargs = broker.submitted[0]
    assert submitted_kwargs["ticker"] == "SPY"
    assert submitted_kwargs["side"] == "buy"
    assert submitted_kwargs["qty"] == Decimal("10")
    assert submitted_kwargs["client_order_id"] == "x-2025-07-04-SPY-buy-0"
    assert captured_updates[0]["order_id"] == 42
    assert captured_updates[0]["status"] == "open"
    assert captured_updates[0]["broker_order_id"] == "alpaca-1"
    assert isinstance(captured_updates[0]["submitted_at"], datetime)
    assert result[0].status == "open"
    assert result[0].broker_order_id == "alpaca-1"


async def test_broker_order_rejected_marks_status_failed(
    captured_updates: list[dict[str, Any]],
) -> None:
    from datetime import date

    broker = _FakeBroker(submit_responses=[BrokerOrderRejected("insufficient buying power")])
    [order] = [_build_order(id=42, ticker="SPY")]
    result = await submit_orders(
        orders=[order],
        broker=broker,  # type: ignore[arg-type]
        session=_NullSession(),  # type: ignore[arg-type]
        ctx=_ctx(),
        settings=_settings(),
        asof=date(2025, 7, 4),
    )
    assert captured_updates[0]["status"] == "failed"
    assert "insufficient" in (captured_updates[0]["rejection_reason"] or "")
    assert result[0].status == "failed"


async def test_broker_unavailable_marks_status_failed(
    captured_updates: list[dict[str, Any]],
) -> None:
    from datetime import date

    broker = _FakeBroker(submit_responses=[BrokerUnavailable("503 timeout")])
    [order] = [_build_order(id=42, ticker="SPY")]
    await submit_orders(
        orders=[order],
        broker=broker,  # type: ignore[arg-type]
        session=_NullSession(),  # type: ignore[arg-type]
        ctx=_ctx(),
        settings=_settings(),
        asof=date(2025, 7, 4),
    )
    assert captured_updates[0]["status"] == "failed"
    assert "503" in (captured_updates[0]["rejection_reason"] or "")


async def test_client_order_id_increments_within_tick(
    captured_updates: list[dict[str, Any]],
) -> None:
    from datetime import date

    broker = _FakeBroker(submit_responses=["a-1", "a-2"])
    orders = [
        _build_order(id=1, ticker="SPY", side="buy", qty="5"),
        _build_order(id=2, ticker="SPY", side="buy", qty="3"),
    ]
    await submit_orders(
        orders=orders,
        broker=broker,  # type: ignore[arg-type]
        session=_NullSession(),  # type: ignore[arg-type]
        ctx=_ctx(),
        settings=_settings(),
        asof=date(2025, 7, 4),
    )
    cois = [s["client_order_id"] for s in broker.submitted]
    assert cois == ["x-2025-07-04-SPY-buy-0", "x-2025-07-04-SPY-buy-1"]
