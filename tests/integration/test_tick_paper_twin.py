"""Paper twin ticking — twin row uses the parent strategy's class."""

from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal
from typing import Any

import httpx
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from tradingtool.clients._alpaca_http import AlpacaHTTP
from tradingtool.clients.brokers.alpaca import AlpacaBroker
from tradingtool.clients.market_data.alpaca_data import AlpacaDataClient
from tradingtool.models import (
    DailySnapshot,
    Market,
    MarketDataDaily,
)
from tradingtool.models import (
    Order as OrderRow,
)
from tradingtool.services.promotion_service import promote_strategy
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


async def _seed_and_promote(db_session: AsyncSession) -> None:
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
    asof = date(2025, 7, 4)
    days: list[date] = []
    d = asof
    while len(days) < 140:
        if d.weekday() < 5:
            days.append(d)
        d -= timedelta(days=1)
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
    await ensure_strategy_rows(db_session)
    start = date(2025, 1, 1)
    for i in range(100):
        db_session.add(
            DailySnapshot(
                strategy_name="dual_momentum_weekly",
                market_code="US",
                mode="paper",
                asof=start + timedelta(days=i),
                equity=Decimal("10000") + Decimal(i),
                cash=Decimal("0"),
                pnl_day=Decimal("1"),
                pnl_cumulative=Decimal(i),
                drawdown=Decimal("0"),
                positions_snapshot={},
            )
        )
    await db_session.flush()
    await promote_strategy(
        session=db_session,
        strategy_name="dual_momentum_weekly",
        capital_eur=Decimal("10000"),
        performed_by="test",
        force=True,
    )


def _broker_factory(settings: Settings) -> Any:
    def _make(mode: str) -> AlpacaBroker:
        def trading_handler(req: httpx.Request) -> httpx.Response:
            if str(req.url).endswith("/v2/clock"):
                return httpx.Response(200, json={"is_open": True})
            if str(req.url).endswith("/v2/orders"):
                return httpx.Response(200, json={"id": f"alpaca-{mode}-1"})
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

    return _make


@pytest.mark.integration
async def test_tick_job_runs_paper_twin_using_parent_class(
    db_session: AsyncSession,
) -> None:
    """After promotion, the twin row exists; tick_strategy_job for the twin
    name resolves to the parent class and produces signals + orders."""
    await _seed_and_promote(db_session)
    settings = _settings()

    await tick_strategy_job(
        strategy_name="dual_momentum_weekly_paper_twin",
        asof=date(2025, 7, 4),
        session=db_session,
        broker_factory=_broker_factory(settings),
        settings=settings,
    )

    twin_orders = (
        (
            await db_session.execute(
                select(OrderRow).where(OrderRow.strategy_name == "dual_momentum_weekly_paper_twin")
            )
        )
        .scalars()
        .all()
    )
    assert len(twin_orders) >= 1
    assert all(o.mode == "paper" for o in twin_orders)
