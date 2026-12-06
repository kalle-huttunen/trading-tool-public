"""ingest_market_data_job — market_universe table → ingest_market_data."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Any

import httpx
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from tradingtool.clients._alpaca_http import AlpacaHTTP
from tradingtool.clients.brokers.alpaca import AlpacaBroker
from tradingtool.clients.market_data.alpaca_data import AlpacaDataClient
from tradingtool.models import Market, MarketDataDaily
from tradingtool.services import market_universe_service as _mu_svc
from tradingtool.services.scheduler.jobs.ingest import (
    ingest_market_data_job,
    universe_for_market,
)
from tradingtool.services.strategy_onboarding import ensure_strategy_rows
from tradingtool.settings import Settings

# Union of the `universe` lists declared by the registered US strategies,
# spelled out so the test does not share code with seed_from_strategies.
_EXPECTED_US_UNIVERSE = {
    # dual_momentum_weekly (risk-on set, SHY benchmark, TLT fallback);
    # also covers defensive_regime_daily (SPY, TLT) and
    # rsi2_mean_reversion_daily (SPY)
    "SPY",
    "QQQ",
    "EFA",
    "EEM",
    "IWM",
    "GLD",
    "SHY",
    "TLT",
    # sector_rotation_monthly
    "XLK",
    "XLF",
    "XLE",
    "XLV",
    "XLP",
    "XLY",
    "XLI",
    "XLB",
    "XLU",
    "XLRE",
    "XLC",
}


def _settings() -> Settings:
    return Settings(
        postgres_user="u",
        postgres_password="p",
        postgres_db="db",
        alpaca_retry_min_wait_seconds=0.001,
        alpaca_retry_max_wait_seconds=0.01,
    )


async def _seed_market(db_session: AsyncSession) -> None:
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


def _broker_factory(settings: Settings, *, bars: dict[str, list[dict[str, Any]]]) -> Any:
    def _make(mode: str) -> AlpacaBroker:
        def trading_handler(req: httpx.Request) -> httpx.Response:
            return httpx.Response(404, json={"message": "not mocked"})

        def data_handler(req: httpx.Request) -> httpx.Response:
            return httpx.Response(200, json={"bars": bars, "next_page_token": None})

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
async def test_universe_for_market_reads_from_market_universe(
    db_session: AsyncSession,
) -> None:
    """universe_for_market sources tickers from market_universe, not
    the strategy-class union. seed_from_strategies populates market_universe
    from registered strategies (as make onboard-strategies does in prod).
    """
    await _seed_market(db_session)
    await ensure_strategy_rows(db_session)
    await _mu_svc.seed_from_strategies(db_session)
    await db_session.flush()
    universe = await universe_for_market(session=db_session, market_code="US")
    assert set(universe) == _EXPECTED_US_UNIVERSE


@pytest.mark.integration
async def test_universe_for_market_halted_strategy_tickers_remain(
    db_session: AsyncSession,
) -> None:
    """Halt is about NEW orders, not data. Halted strategy's tickers remain in
    market_universe and universe_for_market still returns the full union,
    including the tickers only dual_momentum_weekly declares.
    """
    await _seed_market(db_session)
    await ensure_strategy_rows(db_session)
    await _mu_svc.seed_from_strategies(db_session)
    from tradingtool.models import Strategy

    row = (
        await db_session.execute(select(Strategy).where(Strategy.name == "dual_momentum_weekly"))
    ).scalar_one()
    row.status = "halted"
    await db_session.flush()
    universe = await universe_for_market(session=db_session, market_code="US")
    assert set(universe) == _EXPECTED_US_UNIVERSE


@pytest.mark.integration
async def test_ingest_job_pulls_bars_for_universe(
    db_session: AsyncSession,
) -> None:
    await _seed_market(db_session)
    await ensure_strategy_rows(db_session)
    await _mu_svc.seed_from_strategies(db_session)
    await db_session.flush()
    settings = _settings()
    bars = {
        "SPY": [
            {
                "t": "2025-06-02T04:00:00Z",
                "o": 500.0,
                "h": 505.0,
                "l": 499.0,
                "c": 503.0,
                "v": 1000,
            }
        ]
    }
    factory = _broker_factory(settings, bars=bars)
    await ingest_market_data_job(
        market_code="US",
        asof=date(2025, 6, 2),
        session=db_session,
        broker_factory=factory,
    )
    await db_session.flush()
    rows = (
        (await db_session.execute(select(MarketDataDaily).where(MarketDataDaily.ticker == "SPY")))
        .scalars()
        .all()
    )
    assert len(rows) == 1
    assert rows[0].close == Decimal("503.000000")
