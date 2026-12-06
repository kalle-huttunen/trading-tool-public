"""tick_strategy_job — wraps execute_strategy_tick for scheduler dispatch."""

from __future__ import annotations

import logging
from collections.abc import Callable
from datetime import UTC, date, datetime
from typing import Literal

from sqlalchemy.ext.asyncio import AsyncSession

from tradingtool.clients.brokers.base import BaseBroker
from tradingtool.db import get_session
from tradingtool.services.backtest.data_source import DBMarketDataSource
from tradingtool.services.execution_engine import (
    execute_strategy_tick,
    load_strategy_row,
)
from tradingtool.settings import Settings, get_settings
from tradingtool.strategies import resolve_strategy_class

logger = logging.getLogger(__name__)


BrokerFactory = Callable[[Literal["paper", "live"]], BaseBroker]


async def tick_strategy_job(
    *,
    strategy_name: str,
    asof: date | None = None,
    session: AsyncSession | None = None,
    broker_factory: BrokerFactory | None = None,
    settings: Settings | None = None,
) -> None:
    """Run one tick of `strategy_name`."""
    s = settings or get_settings()
    asof_today = asof or datetime.now(UTC).date()

    if session is not None:
        await _run(
            strategy_name=strategy_name,
            asof=asof_today,
            session=session,
            broker_factory=broker_factory or _default_broker_factory(s),
            settings=s,
        )
        return
    async with get_session() as new_session:
        await _run(
            strategy_name=strategy_name,
            asof=asof_today,
            session=new_session,
            broker_factory=broker_factory or _default_broker_factory(s),
            settings=s,
        )
        await new_session.commit()


async def _run(
    *,
    strategy_name: str,
    asof: date,
    session: AsyncSession,
    broker_factory: BrokerFactory,
    settings: Settings,
) -> None:
    cls = resolve_strategy_class(strategy_name)
    strategy = cls()
    strategy_row = await load_strategy_row(session=session, strategy_name=strategy_name)
    if strategy_row is None:
        logger.warning("tick_job_skip_unknown_strategy name=%s", strategy_name)
        return
    mode: Literal["paper", "live"] = strategy_row.mode  # type: ignore[assignment]
    broker = broker_factory(mode)
    try:
        market_data = DBMarketDataSource(session=session)
        orders = await execute_strategy_tick(
            strategy=strategy,
            asof=asof,
            session=session,
            broker=broker,
            market_data=market_data,
            settings=settings,
            persist_as_name=strategy_name,
        )
        logger.info(
            "tick_job_ok strategy=%s asof=%s orders=%d",
            strategy_name,
            asof,
            len(orders),
        )
    finally:
        await broker.close()


def _default_broker_factory(settings: Settings) -> BrokerFactory:
    from tradingtool.clients.brokers.alpaca import AlpacaBroker

    def _make(mode: Literal["paper", "live"]) -> BaseBroker:
        return AlpacaBroker(mode=mode, settings=settings)

    return _make
