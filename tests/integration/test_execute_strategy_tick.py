"""execute_strategy_tick — full end-to-end orchestration.

Uses DBMarketDataSource + the production registry + a mocked AlpacaHTTP
so the broker call doesn't hit the network. Asserts that signals,
orders, and status transitions all land in Postgres."""

from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal
from typing import Any

import httpx
import pytest
from sqlalchemy import select
from sqlalchemy import update as _update
from sqlalchemy.ext.asyncio import AsyncSession

from tradingtool.clients._alpaca_http import AlpacaHTTP
from tradingtool.clients.brokers.alpaca import AlpacaBroker
from tradingtool.clients.market_data.alpaca_data import AlpacaDataClient
from tradingtool.models import (
    Market,
    MarketDataDaily,
    Strategy,
)
from tradingtool.models import (
    Order as OrderRow,
)
from tradingtool.models import (
    Signal as SignalRow,
)
from tradingtool.services import market_universe_service
from tradingtool.services.backtest.data_source import DBMarketDataSource
from tradingtool.services.execution_engine import execute_strategy_tick
from tradingtool.services.strategy_onboarding import ensure_strategy_rows
from tradingtool.settings import Settings


def _settings(**overrides: Any) -> Settings:
    base: dict[str, Any] = {
        "postgres_user": "u",
        "postgres_password": "p",
        "postgres_db": "db",
        "alpaca_retry_min_wait_seconds": 0.001,
        "alpaca_retry_max_wait_seconds": 0.01,
    }
    base.update(overrides)
    return Settings(**base)


def _make_broker(submit_response: Any, *, market_is_open: bool = True) -> AlpacaBroker:
    settings = _settings()

    def trading_handler(request: httpx.Request) -> httpx.Response:
        if str(request.url).endswith("/v2/clock"):
            return httpx.Response(200, json={"is_open": market_is_open})
        if str(request.url).endswith("/v2/orders"):
            if isinstance(submit_response, Exception):
                return httpx.Response(422, json={"message": str(submit_response)})
            return httpx.Response(200, json={"id": submit_response})
        return httpx.Response(404, json={"message": "not mocked"})

    def data_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"bars": {}, "next_page_token": None})

    trading_http = AlpacaHTTP(
        base_url="https://paper-api.alpaca.markets",
        api_key="k",
        api_secret="s",
        settings=settings,
        transport=httpx.MockTransport(trading_handler),
    )
    data_http = AlpacaHTTP(
        base_url="https://data.alpaca.markets",
        api_key="k",
        api_secret="s",
        settings=settings,
        transport=httpx.MockTransport(data_handler),
    )
    data_client = AlpacaDataClient(data_http, settings=settings)
    return AlpacaBroker(
        mode="paper",
        trading_http=trading_http,
        data_client=data_client,
        settings=settings,
    )


async def _seed_market_and_bars(db_session: AsyncSession, *, asof: date) -> None:
    db_session.add(
        Market(
            code="US",
            timezone="America/New_York",
            currency="USD",
            calendar="NYSE",
            broker_binding="alpaca",
        )
    )
    # Linearly-increasing closes per ticker so dual_momentum_weekly picks
    # the highest-drift ones (SPY + QQQ).
    tickers_drift = {
        "SPY": 1.0,
        "QQQ": 0.9,
        "EFA": 0.5,
        "EEM": 0.4,
        "IWM": 0.6,
        "GLD": 0.3,
        "SHY": 0.1,  # benchmark
        "TLT": 0.2,
    }
    asof_idx = 140
    days: list[date] = []
    d = asof
    while len(days) < asof_idx:
        if d.weekday() < 5:
            days.append(d)
        d = d - timedelta(days=1)
    days.reverse()

    for ticker, drift in tickers_drift.items():
        for i, bar_date in enumerate(days):
            price = Decimal("100") + Decimal(str(drift)) * Decimal(i)
            db_session.add(
                MarketDataDaily(
                    market_code="US",
                    ticker=ticker,
                    asof=bar_date,
                    open=price,
                    high=price * Decimal("1.01"),
                    low=price * Decimal("0.99"),
                    close=price,
                    volume=1_000_000,
                )
            )
    await db_session.flush()


async def _seed_cash_balance(db_session: AsyncSession, strategy_name: str, cash: Decimal) -> None:
    """Seed cash_balance on a strategy row (simulates ledger state)."""
    await db_session.execute(
        _update(Strategy).where(Strategy.name == strategy_name).values(cash_balance=cash)
    )
    await db_session.flush()


@pytest.mark.integration
async def test_dual_momentum_weekly_tick_writes_signals_and_orders(
    db_session: AsyncSession,
) -> None:
    """Full path: tick a Friday → 2 TargetWeight signals → 2 buy orders → 2 broker submits."""
    asof = date(2025, 7, 4)
    await _seed_market_and_bars(db_session, asof=asof)
    await ensure_strategy_rows(db_session)
    await market_universe_service.seed_from_strategies(db_session)
    # Both capital_allocated and cash_balance must be non-zero: _compute_equity
    # raises on zero capital (Task 11) and the ledger reads cash_balance.
    await db_session.execute(
        _update(Strategy)
        .where(Strategy.name == "dual_momentum_weekly")
        .values(capital_allocated=Decimal("10000"))
    )
    await db_session.flush()
    await _seed_cash_balance(db_session, "dual_momentum_weekly", Decimal("10000"))
    broker = _make_broker(submit_response="alpaca-test-1")

    from tradingtool.strategies.dual_momentum_weekly import DualMomentumWeekly

    try:
        result = await execute_strategy_tick(
            strategy=DualMomentumWeekly(),
            asof=asof,
            session=db_session,
            broker=broker,
            market_data=DBMarketDataSource(session=db_session),
            settings=_settings(),
        )
    finally:
        await broker.close()

    signal_rows = (
        (
            await db_session.execute(
                select(SignalRow).where(SignalRow.strategy_name == "dual_momentum_weekly")
            )
        )
        .scalars()
        .all()
    )
    assert len(signal_rows) == 2
    assert {r.ticker for r in signal_rows} == {"SPY", "QQQ"}

    order_rows = (
        (
            await db_session.execute(
                select(OrderRow).where(OrderRow.strategy_name == "dual_momentum_weekly")
            )
        )
        .scalars()
        .all()
    )
    assert len(order_rows) == 2
    for row in order_rows:
        assert row.status == "open"
        assert row.broker_order_id == "alpaca-test-1"
        assert row.submitted_at is not None

    assert len(result) == 2
    assert all(o.status == "open" for o in result)


@pytest.mark.integration
async def test_halted_strategy_skips_submission(db_session: AsyncSession) -> None:
    """A halted strategy returns [] — no signals, no orders, no broker calls."""
    asof = date(2025, 7, 4)
    await _seed_market_and_bars(db_session, asof=asof)
    await ensure_strategy_rows(db_session)
    strategy_row = (
        await db_session.execute(select(Strategy).where(Strategy.name == "dual_momentum_weekly"))
    ).scalar_one()
    strategy_row.status = "halted"
    await db_session.flush()

    broker = _make_broker(submit_response="should-not-be-called")
    from tradingtool.strategies.dual_momentum_weekly import DualMomentumWeekly

    try:
        result = await execute_strategy_tick(
            strategy=DualMomentumWeekly(),
            asof=asof,
            session=db_session,
            broker=broker,
            market_data=DBMarketDataSource(session=db_session),
            settings=_settings(),
        )
    finally:
        await broker.close()

    # Halted: orchestrator returns [] before generating signals.
    assert result == []
    order_rows = (
        (
            await db_session.execute(
                select(OrderRow).where(OrderRow.strategy_name == "dual_momentum_weekly")
            )
        )
        .scalars()
        .all()
    )
    assert order_rows == []
