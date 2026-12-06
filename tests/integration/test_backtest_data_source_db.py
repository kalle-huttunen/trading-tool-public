"""DBMarketDataSource — reads market_data_daily. Round-trip via Postgres."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from tradingtool.models import Market, MarketDataDaily
from tradingtool.services.backtest.data_source import DBMarketDataSource


async def _seed(db_session: AsyncSession) -> None:
    """US market + 5 days of bars for SPY and QQQ."""
    db_session.add(
        Market(
            code="US",
            timezone="America/New_York",
            currency="USD",
            calendar="NYSE",
            broker_binding="alpaca",
        )
    )
    for i, asof in enumerate(
        [
            date(2025, 1, 6),  # Mon
            date(2025, 1, 7),
            date(2025, 1, 8),
            date(2025, 1, 9),
            date(2025, 1, 10),  # Fri
        ]
    ):
        for ticker, base in [("SPY", 500), ("QQQ", 450)]:
            db_session.add(
                MarketDataDaily(
                    market_code="US",
                    ticker=ticker,
                    asof=asof,
                    open=Decimal(f"{base + i}.10"),
                    high=Decimal(f"{base + i}.50"),
                    low=Decimal(f"{base + i - 1}.00"),
                    close=Decimal(f"{base + i}.00"),
                    volume=1_000_000,
                )
            )
    await db_session.flush()


@pytest.mark.integration
async def test_trading_days_reads_distinct_asofs(db_session: AsyncSession) -> None:
    await _seed(db_session)
    src = DBMarketDataSource(session=db_session)
    days = await src.trading_days("US", date(2025, 1, 6), date(2025, 1, 10))
    assert days == [
        date(2025, 1, 6),
        date(2025, 1, 7),
        date(2025, 1, 8),
        date(2025, 1, 9),
        date(2025, 1, 10),
    ]


@pytest.mark.integration
async def test_trading_days_filters_range(db_session: AsyncSession) -> None:
    await _seed(db_session)
    src = DBMarketDataSource(session=db_session)
    days = await src.trading_days("US", date(2025, 1, 7), date(2025, 1, 9))
    assert days == [date(2025, 1, 7), date(2025, 1, 8), date(2025, 1, 9)]


@pytest.mark.integration
async def test_history_window_returns_wide_dataframe(db_session: AsyncSession) -> None:
    await _seed(db_session)
    src = DBMarketDataSource(session=db_session)
    window = await src.history_window(
        asof=date(2025, 1, 10),
        tickers=["SPY", "QQQ"],
        lookback=3,
    )
    # 3 rows, last 3 dates
    assert len(window) == 3
    # MultiIndex columns: (SPY, close/open/...), (QQQ, ...)
    tickers = set(window.columns.get_level_values("ticker"))
    assert tickers == {"SPY", "QQQ"}
    # SPY close on 2025-01-10 (index +4): 504.00
    spy_close_last = window[("SPY", "close")].iloc[-1]
    assert float(spy_close_last) == pytest.approx(504.0)


@pytest.mark.integration
async def test_history_window_unknown_ticker_raises(db_session: AsyncSession) -> None:
    await _seed(db_session)
    src = DBMarketDataSource(session=db_session)
    with pytest.raises(KeyError, match="EFA"):
        await src.history_window(asof=date(2025, 1, 10), tickers=["SPY", "EFA"], lookback=3)


@pytest.mark.integration
async def test_next_open_prices_returns_next_day_open(db_session: AsyncSession) -> None:
    await _seed(db_session)
    src = DBMarketDataSource(session=db_session)
    nxt = await src.next_open_prices(asof=date(2025, 1, 6), tickers=["SPY", "QQQ"])
    assert nxt is not None
    # 2025-01-07 is index 1 → SPY open = 501.10, QQQ open = 451.10
    assert nxt["SPY"] == Decimal("501.10")
    assert nxt["QQQ"] == Decimal("451.10")


@pytest.mark.integration
async def test_next_open_prices_returns_none_at_last_day(db_session: AsyncSession) -> None:
    await _seed(db_session)
    src = DBMarketDataSource(session=db_session)
    nxt = await src.next_open_prices(asof=date(2025, 1, 10), tickers=["SPY"])
    assert nxt is None
