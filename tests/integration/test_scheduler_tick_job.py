"""tick_strategy_job — wraps execute_strategy_tick for the scheduler."""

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
from tradingtool.models import Market, MarketDataDaily, Strategy
from tradingtool.models import Order as OrderRow
from tradingtool.services import market_universe_service
from tradingtool.services.scheduler.jobs.tick import tick_strategy_job
from tradingtool.services.strategy_onboarding import ensure_strategy_rows
from tradingtool.settings import Settings


def _settings() -> Settings:
    return Settings(
        postgres_user="u",
        postgres_password="p",
        postgres_db="db",
        alpaca_retry_min_wait_seconds=0.001,
        alpaca_retry_max_wait_seconds=0.01,
    )


async def _seed_bars(db_session: AsyncSession, *, asof: date) -> None:
    db_session.add(
        Market(
            code="US",
            timezone="America/New_York",
            currency="USD",
            calendar="NYSE",
            broker_binding="alpaca",
        )
    )
    tickers_drift = {
        "SPY": 1.0,
        "QQQ": 0.9,
        "EFA": 0.5,
        "EEM": 0.4,
        "IWM": 0.6,
        "GLD": 0.3,
        "SHY": 0.1,
        "TLT": 0.2,
    }
    days: list[date] = []
    d = asof
    while len(days) < 140:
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


def _make_broker_factory(settings: Settings) -> Any:
    def _make_broker(mode: str) -> AlpacaBroker:
        def trading_handler(req: httpx.Request) -> httpx.Response:
            if str(req.url).endswith("/v2/clock"):
                return httpx.Response(200, json={"is_open": True})
            if str(req.url).endswith("/v2/orders"):
                return httpx.Response(200, json={"id": "alpaca-test-1"})
            return httpx.Response(404, json={"message": "not mocked"})

        def data_handler(req: httpx.Request) -> httpx.Response:
            return httpx.Response(200, json={"bars": {}, "next_page_token": None})

        thttp = AlpacaHTTP(
            base_url="https://paper-api.alpaca.markets",
            api_key="k",
            api_secret="s",
            settings=settings,
            transport=httpx.MockTransport(trading_handler),
        )
        dhttp = AlpacaHTTP(
            base_url="https://data.alpaca.markets",
            api_key="k",
            api_secret="s",
            settings=settings,
            transport=httpx.MockTransport(data_handler),
        )
        return AlpacaBroker(
            mode=mode,  # type: ignore[arg-type]
            trading_http=thttp,
            data_client=AlpacaDataClient(dhttp, settings=settings),
            settings=settings,
        )

    return _make_broker


@pytest.mark.integration
async def test_tick_job_runs_strategy_against_db(db_session: AsyncSession) -> None:
    asof = date(2025, 7, 4)
    await _seed_bars(db_session, asof=asof)
    await ensure_strategy_rows(db_session)
    await market_universe_service.seed_from_strategies(db_session)
    # Both capital_allocated and cash_balance must be non-zero: _compute_equity
    # raises on zero capital (Task 11) and the ledger reads cash_balance.
    await db_session.execute(
        _update(Strategy)
        .where(Strategy.name == "dual_momentum_weekly")
        .values(capital_allocated=Decimal("10000"), cash_balance=Decimal("10000"))
    )
    await db_session.flush()

    settings = _settings()
    broker_factory = _make_broker_factory(settings)

    await tick_strategy_job(
        strategy_name="dual_momentum_weekly",
        asof=asof,
        session=db_session,
        broker_factory=broker_factory,
        settings=settings,
    )

    order_rows = (
        (
            await db_session.execute(
                select(OrderRow).where(OrderRow.strategy_name == "dual_momentum_weekly")
            )
        )
        .scalars()
        .all()
    )
    assert len(order_rows) >= 1
    assert all(r.status == "open" for r in order_rows)
