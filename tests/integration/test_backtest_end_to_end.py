"""End-to-end backtest of dual_momentum_weekly against synthetic prices.

The fixture builds enough history that the strategy can compute its
126-day return on multiple Fridays, generate signals, and the engine
fills them at next-Monday opens.

This is the v1 baseline behavior lock-in. The Antonacci literature
comparison itself is deferred — see Plan 4's "Notes on design decisions"
and the backtest-engine card section 8."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

import numpy as np
import pandas as pd
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from tradingtool.models import BacktestRun, Market, MarketDataDaily
from tradingtool.services.backtest import (
    DBMarketDataSource,
    run_backtest,
    save_backtest_result,
)
from tradingtool.strategies.dual_momentum_weekly import DualMomentumWeekly


def _build_synthetic_bars(start: date, n_days: int) -> dict[str, dict[date, dict[str, Decimal]]]:
    """Generate deterministic OHLCV for the dual_momentum_weekly universe."""
    rng = np.random.default_rng(seed=42)
    tickers_drift = {
        "SPY": 0.0006,
        "QQQ": 0.0005,
        "EFA": 0.0002,
        "EEM": 0.0001,
        "IWM": 0.0003,
        "GLD": 0.0001,
        "SHY": 0.00005,
        "TLT": -0.0002,
    }
    bdays = pd.date_range(start, periods=n_days, freq="B")
    bars: dict[str, dict[date, dict[str, Decimal]]] = {}
    for ticker, drift in tickers_drift.items():
        price = 100.0
        bars[ticker] = {}
        for d in bdays:
            shock = float(rng.normal(0, 0.005))
            price *= 1.0 + drift + shock
            asof = d.date()
            close = round(price, 4)
            open_ = round(price * (1 + float(rng.normal(0, 0.002))), 4)
            high = max(open_, close) * 1.005
            low = min(open_, close) * 0.995
            bars[ticker][asof] = {
                "open": Decimal(str(round(open_, 4))),
                "high": Decimal(str(round(high, 4))),
                "low": Decimal(str(round(low, 4))),
                "close": Decimal(str(close)),
                "volume": Decimal("1000000"),
            }
    return bars


async def _seed_market_data(
    db_session: AsyncSession,
    bars: dict[str, dict[date, dict[str, Decimal]]],
) -> None:
    db_session.add(
        Market(
            code="US",
            timezone="America/New_York",
            currency="USD",
            calendar="NYSE",
            broker_binding="alpaca",
        )
    )
    for ticker, per_date in bars.items():
        for asof, ohlcv in per_date.items():
            db_session.add(
                MarketDataDaily(
                    market_code="US",
                    ticker=ticker,
                    asof=asof,
                    open=ohlcv["open"],
                    high=ohlcv["high"],
                    low=ohlcv["low"],
                    close=ohlcv["close"],
                    volume=int(ohlcv["volume"]),
                )
            )
    await db_session.flush()


@pytest.mark.integration
async def test_dual_momentum_weekly_runs_end_to_end(db_session: AsyncSession) -> None:
    """Full pipeline: seed bars → run engine → save → fetch row."""
    n_days = 260  # ~1 year — covers lookback + several weekly ticks
    start = date(2024, 1, 1)
    bars = _build_synthetic_bars(start, n_days)
    await _seed_market_data(db_session, bars)

    market_data = DBMarketDataSource(session=db_session)
    strategy = DualMomentumWeekly()
    last_asof = max(max(per_date) for per_date in bars.values())
    backtest_start = sorted(bars["SPY"])[140]
    result = await run_backtest(
        strategy=strategy,
        start=backtest_start,
        end=last_asof,
        initial_equity=Decimal("10000"),
        market_data=market_data,
        slippage_bps=5.0,
        commission_per_share=Decimal("0"),
    )

    # Shape assertions.
    assert result.strategy_name == "dual_momentum_weekly"
    assert len(result.equity_curve) > 0
    # The strategy ticks weekly; we expect at least a handful of trades.
    assert len(result.trades) >= 2
    # Summary metrics are finite (not NaN).
    s = result.summary
    assert s.initial_equity == Decimal("10000")
    assert s.final_equity > Decimal("0")
    import math

    for f in (s.total_return, s.annualized_return, s.sharpe, s.sortino, s.calmar):
        assert isinstance(f, float)
        assert not math.isnan(f)
    # by_year keys are year strings.
    assert all(len(k) == 4 and k.isdigit() for k in result.by_year)

    # Persistence round-trip.
    backtest_id = await save_backtest_result(session=db_session, result=result)
    db_session.expire_all()
    row = (
        await db_session.execute(select(BacktestRun).where(BacktestRun.id == backtest_id))
    ).scalar_one()
    assert row.strategy_name == "dual_momentum_weekly"
    assert row.config_hash == result.config_hash
    assert row.equity_curve["points"][0]["equity"] == str(result.equity_curve[0].equity)
