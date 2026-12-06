"""End-to-end quarantine gate: execute_strategy_tick honors a seeded row.

Seeds market data so DualMomentumWeekly emits a buy for TLT (by making TLT
the top-drifting ticker). Then seeds a ticker_quarantines row for TLT.
The gate drops the buy before risk caps run, before orders are persisted,
before the broker is called.

Uses the same broker-mock pattern as test_execute_strategy_tick.py.
"""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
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
from tradingtool.services import quarantine_service as qs
from tradingtool.services.backtest.data_source import DBMarketDataSource
from tradingtool.services.execution_engine import execute_strategy_tick
from tradingtool.services.strategy_onboarding import ensure_strategy_rows
from tradingtool.settings import Settings

pytestmark = pytest.mark.integration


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


def _make_broker(*, market_is_open: bool = True) -> AlpacaBroker:
    settings = _settings()

    def trading_handler(request: httpx.Request) -> httpx.Response:
        if str(request.url).endswith("/v2/clock"):
            return httpx.Response(200, json={"is_open": market_is_open})
        if str(request.url).endswith("/v2/orders"):
            return httpx.Response(200, json={"id": "quarantine-test-order-id"})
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
    # TLT gets the highest drift so DualMomentumWeekly picks it as a winner.
    # SPY gets second-highest drift to be the other pick.
    tickers_drift = {
        "SPY": 0.9,
        "QQQ": 0.5,
        "EFA": 0.4,
        "EEM": 0.3,
        "IWM": 0.2,
        "GLD": 0.1,
        "SHY": 0.05,  # benchmark
        "TLT": 1.0,  # highest drift → picked first by dual-momentum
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


@pytest.mark.integration
async def test_execute_tick_drops_quarantined_buy(db_session: AsyncSession) -> None:
    """execute_strategy_tick must NOT submit orders for a quarantined buy.

    Setup: TLT has the highest momentum so DualMomentumWeekly would emit a
    TargetWeight(TLT, ...) buy. We quarantine TLT. The gate must drop it —
    no Order row in the DB, no broker call.
    """
    from tradingtool.strategies.dual_momentum_weekly import DualMomentumWeekly

    asof = date(2025, 7, 4)  # Friday
    await _seed_market_and_bars(db_session, asof=asof)
    await ensure_strategy_rows(db_session)
    await market_universe_service.seed_from_strategies(db_session)

    await db_session.execute(
        _update(Strategy)
        .where(Strategy.name == "dual_momentum_weekly")
        .values(capital_allocated=Decimal("10000"))
    )
    await db_session.flush()
    # Seed cash_balance so the ledger read returns a non-zero value.
    await db_session.execute(
        _update(Strategy)
        .where(Strategy.name == "dual_momentum_weekly")
        .values(cash_balance=Decimal("10000"))
    )
    await db_session.flush()

    # Quarantine TLT for this strategy.
    await qs.quarantine_ticker(
        db_session,
        strategy_name="dual_momentum_weekly",
        ticker="TLT",
        expires_at=datetime.now(UTC) + timedelta(hours=12),
        source="news",
        reason="seeded by quarantine integration test",
    )
    await db_session.flush()

    broker = _make_broker()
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

    # TLT buy must have been dropped by the quarantine gate.
    # result may be empty (all buys quarantined) or contain only non-TLT orders.
    tlt_orders = [o for o in result if o.ticker == "TLT" and o.side == "buy"]
    assert tlt_orders == [], f"Expected no TLT buy orders but got: {tlt_orders}"

    # Confirm nothing persisted to the DB for TLT buys either.
    db_tlt_buys = (
        (
            await db_session.execute(
                select(OrderRow).where(
                    OrderRow.strategy_name == "dual_momentum_weekly",
                    OrderRow.ticker == "TLT",
                    OrderRow.side == "buy",
                )
            )
        )
        .scalars()
        .all()
    )
    assert db_tlt_buys == [], f"Expected no persisted TLT buy rows but found: {db_tlt_buys}"
