"""check_pre_trade — gates that fire before broker submission.

Tests use a minimal in-memory broker double + a simple strategy row dict
to avoid pulling in real Alpaca / SQLAlchemy fixtures."""

from dataclasses import dataclass
from typing import Any, Literal

from tradingtool.services.execution_engine import (
    PreTradeContext,
    RejectionReason,
    check_pre_trade,
)
from tradingtool.settings import Settings


@dataclass
class _DummyBroker:
    name: str = "dummy"
    mode: Literal["paper", "live"] = "paper"
    market_open: bool = True

    async def is_market_open(self) -> bool:
        return self.market_open


def _settings(**overrides: Any) -> Settings:
    base: dict[str, Any] = {
        "postgres_user": "u",
        "postgres_password": "p",
        "postgres_db": "db",
    }
    base.update(overrides)
    return Settings(**base)


async def test_halted_strategy_rejected_regardless_of_mode() -> None:
    ctx = PreTradeContext(
        strategy_name="x",
        strategy_mode="paper",
        strategy_status="halted",
        live_strategy_count=0,
    )
    result = await check_pre_trade(
        ctx=ctx,
        broker=_DummyBroker(),
        settings=_settings(),  # type: ignore[arg-type]
    )
    assert result == RejectionReason.GATE_STRATEGY_HALTED


async def test_enabled_paper_strategy_passes_with_market_open() -> None:
    ctx = PreTradeContext(
        strategy_name="x",
        strategy_mode="paper",
        strategy_status="enabled",
        live_strategy_count=0,
    )
    result = await check_pre_trade(
        ctx=ctx,
        broker=_DummyBroker(market_open=True),
        settings=_settings(),  # type: ignore[arg-type]
    )
    assert result is None


async def test_market_closed_rejects_with_pre_market_closed() -> None:
    ctx = PreTradeContext(
        strategy_name="x",
        strategy_mode="paper",
        strategy_status="enabled",
        live_strategy_count=0,
    )
    result = await check_pre_trade(
        ctx=ctx,
        broker=_DummyBroker(market_open=False),
        settings=_settings(),  # type: ignore[arg-type]
    )
    assert result == RejectionReason.PRE_MARKET_CLOSED


async def test_live_mode_with_disabled_flag_is_rejected() -> None:
    ctx = PreTradeContext(
        strategy_name="x",
        strategy_mode="live",
        strategy_status="enabled",
        live_strategy_count=0,
    )
    result = await check_pre_trade(
        ctx=ctx,
        broker=_DummyBroker(market_open=True),  # type: ignore[arg-type]
        settings=_settings(live_trading_enabled=False),
    )
    assert result == RejectionReason.GATE_LIVE_TRADING_DISABLED


async def test_live_mode_with_enabled_flag_passes() -> None:
    ctx = PreTradeContext(
        strategy_name="x",
        strategy_mode="live",
        strategy_status="enabled",
        live_strategy_count=1,
    )
    result = await check_pre_trade(
        ctx=ctx,
        broker=_DummyBroker(market_open=True),  # type: ignore[arg-type]
        settings=_settings(live_trading_enabled=True, system_max_live_strategies=3),
    )
    assert result is None


async def test_live_strategy_count_at_cap_passes_over_cap_rejects() -> None:
    """At-cap is OK (the strategy itself is one of the 3); over-cap rejects."""
    ctx_at = PreTradeContext(
        strategy_name="x",
        strategy_mode="live",
        strategy_status="enabled",
        live_strategy_count=3,
    )
    assert (
        await check_pre_trade(
            ctx=ctx_at,
            broker=_DummyBroker(market_open=True),  # type: ignore[arg-type]
            settings=_settings(live_trading_enabled=True, system_max_live_strategies=3),
        )
        is None
    )
    ctx_over = PreTradeContext(
        strategy_name="x",
        strategy_mode="live",
        strategy_status="enabled",
        live_strategy_count=4,
    )
    assert (
        await check_pre_trade(
            ctx=ctx_over,
            broker=_DummyBroker(market_open=True),  # type: ignore[arg-type]
            settings=_settings(live_trading_enabled=True, system_max_live_strategies=3),
        )
        == RejectionReason.GATE_SYSTEM_LIVE_STRATEGY_LIMIT
    )


async def test_paper_mode_ignores_live_trading_disabled() -> None:
    ctx = PreTradeContext(
        strategy_name="x",
        strategy_mode="paper",
        strategy_status="enabled",
        live_strategy_count=999,
    )
    result = await check_pre_trade(
        ctx=ctx,
        broker=_DummyBroker(market_open=True),  # type: ignore[arg-type]
        settings=_settings(live_trading_enabled=False, system_max_live_strategies=1),
    )
    assert result is None
