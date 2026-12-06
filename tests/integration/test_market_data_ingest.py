"""Round-trip integration test for ingest_market_data.

Uses an in-memory fake broker (no httpx; no MockTransport) to focus on
the persistence path. The fake satisfies BaseBroker via duck typing — we
only need historical_bars for this test.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from typing import Any, Literal

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from tradingtool.clients.brokers.base import (
    BrokerAccount,
    BrokerFill,
    BrokerOrderStatus,
    BrokerPosition,
    HistoricalBar,
)
from tradingtool.models import Market, MarketDataDaily
from tradingtool.services.market_data_service import ingest_market_data


@dataclass
class FakeBroker:
    """Minimal broker double — satisfies the data-side surface only."""

    name: str = "fake"
    mode: Literal["paper", "live"] = "paper"
    bars: list[HistoricalBar] = field(default_factory=list)
    historical_calls: int = 0

    async def historical_bars(
        self, tickers: list[str], start: date, end: date
    ) -> list[HistoricalBar]:
        self.historical_calls += 1
        return [b for b in self.bars if b.ticker in tickers and start <= b.asof <= end]

    async def submit_order(self, *args: Any, **kwargs: Any) -> str:  # pragma: no cover
        raise NotImplementedError

    async def cancel_order(self, *args: Any, **kwargs: Any) -> None:  # pragma: no cover
        raise NotImplementedError

    async def get_order(self, *args: Any, **kwargs: Any) -> BrokerOrderStatus:  # pragma: no cover
        raise NotImplementedError

    async def get_fills_since(
        self, *args: Any, **kwargs: Any
    ) -> list[BrokerFill]:  # pragma: no cover
        raise NotImplementedError

    async def get_account(self) -> BrokerAccount:  # pragma: no cover
        raise NotImplementedError

    async def list_positions(self) -> list[BrokerPosition]:  # pragma: no cover
        raise NotImplementedError

    async def is_market_open(self) -> bool:  # pragma: no cover
        raise NotImplementedError

    async def close(self) -> None:
        return None


async def _seed_us_market(db_session: AsyncSession) -> None:
    """Tests run inside a per-test transaction (rolled back on teardown).
    Each test that needs the US market FK target seeds it locally."""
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


@pytest.mark.integration
async def test_ingest_inserts_new_rows(db_session: AsyncSession) -> None:
    await _seed_us_market(db_session)
    broker = FakeBroker(
        bars=[
            HistoricalBar(
                ticker="SPY",
                asof=date(2025, 6, 2),
                open=Decimal("500.00"),
                high=Decimal("505.00"),
                low=Decimal("499.00"),
                close=Decimal("503.00"),
                volume=1000,
            ),
            HistoricalBar(
                ticker="SPY",
                asof=date(2025, 6, 3),
                open=Decimal("503.00"),
                high=Decimal("507.00"),
                low=Decimal("502.00"),
                close=Decimal("506.00"),
                volume=1200,
            ),
        ],
    )
    count = await ingest_market_data(
        broker=broker,
        session=db_session,
        market_code="US",
        tickers=["SPY"],
        start=date(2025, 6, 2),
        end=date(2025, 6, 3),
    )
    assert count == 2
    rows = (
        (await db_session.execute(select(MarketDataDaily).where(MarketDataDaily.ticker == "SPY")))
        .scalars()
        .all()
    )
    assert len(rows) == 2
    assert {r.asof for r in rows} == {date(2025, 6, 2), date(2025, 6, 3)}
    assert next(r for r in rows if r.asof == date(2025, 6, 2)).close == Decimal("503.000000")


@pytest.mark.integration
async def test_ingest_is_idempotent_on_replay(db_session: AsyncSession) -> None:
    """Re-running the ingest for the same window must not duplicate-key-error;
    instead it must overwrite the bar (latest-write-wins) and bump
    ingested_at."""
    await _seed_us_market(db_session)
    broker = FakeBroker(
        bars=[
            HistoricalBar(
                ticker="QQQ",
                asof=date(2025, 6, 2),
                open=Decimal("440.00"),
                high=Decimal("445.00"),
                low=Decimal("439.00"),
                close=Decimal("443.00"),
                volume=2000,
            ),
        ],
    )
    first = await ingest_market_data(
        broker=broker,
        session=db_session,
        market_code="US",
        tickers=["QQQ"],
        start=date(2025, 6, 2),
        end=date(2025, 6, 2),
    )
    assert first == 1
    first_row = (
        await db_session.execute(
            select(MarketDataDaily).where(
                MarketDataDaily.ticker == "QQQ", MarketDataDaily.asof == date(2025, 6, 2)
            )
        )
    ).scalar_one()
    first_ingested_at = first_row.ingested_at

    # Mutate the broker's bar (simulate a corrected upstream value) and re-ingest.
    broker.bars = [
        HistoricalBar(
            ticker="QQQ",
            asof=date(2025, 6, 2),
            open=Decimal("440.00"),
            high=Decimal("445.00"),
            low=Decimal("439.00"),
            close=Decimal("444.50"),  # corrected close
            volume=2050,
        ),
    ]
    second = await ingest_market_data(
        broker=broker,
        session=db_session,
        market_code="US",
        tickers=["QQQ"],
        start=date(2025, 6, 2),
        end=date(2025, 6, 2),
    )
    assert second == 1  # one row affected (UPDATE)

    # The raw ON CONFLICT DO UPDATE bypasses the ORM identity map.
    # Drop cached state so the next SELECT re-fetches columns from the DB.
    db_session.expire_all()
    rows = (
        (await db_session.execute(select(MarketDataDaily).where(MarketDataDaily.ticker == "QQQ")))
        .scalars()
        .all()
    )
    assert len(rows) == 1, "must not have duplicated the row"
    row = rows[0]
    assert row.close == Decimal("444.500000")
    assert row.volume == 2050
    assert row.ingested_at >= first_ingested_at


@pytest.mark.integration
async def test_ingest_empty_response_returns_zero(db_session: AsyncSession) -> None:
    """Pre-IPO date range, delisted symbol, or weekend-only window: the
    broker returns no bars; the service writes nothing and returns 0."""
    await _seed_us_market(db_session)
    broker = FakeBroker(bars=[])
    count = await ingest_market_data(
        broker=broker,
        session=db_session,
        market_code="US",
        tickers=["DELISTED"],
        start=date(2025, 6, 2),
        end=date(2025, 6, 2),
    )
    assert count == 0


@pytest.mark.integration
async def test_ingest_multi_ticker_one_call(db_session: AsyncSession) -> None:
    """The service makes a single broker call (fan-out is the broker's
    job); per-ticker rows land in the same transaction."""
    await _seed_us_market(db_session)
    broker = FakeBroker(
        bars=[
            HistoricalBar(
                ticker="SPY",
                asof=date(2025, 6, 2),
                open=Decimal("500"),
                high=Decimal("501"),
                low=Decimal("499"),
                close=Decimal("500"),
                volume=1,
            ),
            HistoricalBar(
                ticker="QQQ",
                asof=date(2025, 6, 2),
                open=Decimal("440"),
                high=Decimal("441"),
                low=Decimal("439"),
                close=Decimal("440"),
                volume=1,
            ),
        ],
    )
    count = await ingest_market_data(
        broker=broker,
        session=db_session,
        market_code="US",
        tickers=["SPY", "QQQ"],
        start=date(2025, 6, 2),
        end=date(2025, 6, 2),
    )
    assert count == 2
    assert broker.historical_calls == 1
