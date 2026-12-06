"""Engine loop tests.

Use the InMemoryMarketDataSource so all inputs are controlled. A trivial
"buy and hold SPY" strategy is defined inline; the test asserts the
engine processed the right ticks, sized correctly, recorded the
expected equity, and produced sane summary metrics.

The full dual_momentum_weekly end-to-end test lives in the integration
tier (Task 9) so this file stays focused on engine plumbing."""

from datetime import date
from decimal import Decimal
from typing import Any

import pandas as pd
import pytest

from tradingtool.schemas import Position, Signal, TargetWeight
from tradingtool.services.backtest.data_source import InMemoryMarketDataSource
from tradingtool.services.backtest.engine import run_backtest
from tradingtool.services.cash_ledger_service import compute_fill_cash_delta
from tradingtool.strategies.base import (
    BaseStrategy,
    Cadence,
    PromotionCriteria,
    RiskConfig,
)


class _BuyAndHoldSPY(BaseStrategy):
    """100% SPY on every daily tick. Engine should buy on day 1 and hold."""

    name = "buy_and_hold_spy_test"
    markets = ["US"]
    cadence = Cadence.DAILY_AFTER_CLOSE
    universe = ["SPY"]
    lookback_bars = 1
    # 100% single-name allocation; risk caps must allow it.
    risk = RiskConfig(max_position_pct=1.0, max_gross_exposure=1.0)
    promotion_criteria = PromotionCriteria()

    def generate_signals(
        self,
        asof: date,
        history: pd.DataFrame,
        current_positions: dict[str, Position],
    ) -> list[Signal]:
        return [TargetWeight(ticker="SPY", weight=1.0)]


def _build_constant_price_bars(
    *,
    ticker: str,
    n_days: int,
    open_price: float,
    close_price: float,
    start: date = date(2025, 1, 6),
) -> pd.DataFrame:
    """A simple bar fixture with constant open + close prices."""
    index = pd.date_range(start, periods=n_days, freq="B")
    frames: dict[tuple[str, str], Any] = {
        (ticker, "open"): pd.Series([open_price] * n_days, index=index, dtype=float),
        (ticker, "close"): pd.Series([close_price] * n_days, index=index, dtype=float),
        (ticker, "high"): pd.Series(
            [max(open_price, close_price)] * n_days, index=index, dtype=float
        ),
        (ticker, "low"): pd.Series(
            [min(open_price, close_price)] * n_days, index=index, dtype=float
        ),
        (ticker, "volume"): pd.Series([1_000_000] * n_days, index=index, dtype=float),
    }
    df = pd.DataFrame(frames)
    df.columns = pd.MultiIndex.from_tuples(list(df.columns), names=["ticker", "field"])
    return df


async def test_engine_emits_one_equity_point_per_trading_day() -> None:
    src = InMemoryMarketDataSource(
        market_code="US",
        bars=_build_constant_price_bars(
            ticker="SPY", n_days=5, open_price=100.0, close_price=100.0
        ),
    )
    result = await run_backtest(
        strategy=_BuyAndHoldSPY(),
        start=date(2025, 1, 6),
        end=date(2025, 1, 10),
        initial_equity=Decimal("10000"),
        market_data=src,
        slippage_bps=0.0,
        commission_per_share=Decimal("0"),
    )
    assert len(result.equity_curve) == 5


async def test_engine_buys_on_first_tick_and_holds() -> None:
    """Day 1: tick generates signal. Day 2: fill at open. Days 2-5: hold.
    With prices constant, equity stays at initial."""
    src = InMemoryMarketDataSource(
        market_code="US",
        bars=_build_constant_price_bars(
            ticker="SPY", n_days=5, open_price=100.0, close_price=100.0
        ),
    )
    result = await run_backtest(
        strategy=_BuyAndHoldSPY(),
        start=date(2025, 1, 6),
        end=date(2025, 1, 10),
        initial_equity=Decimal("10000"),
        market_data=src,
        slippage_bps=0.0,
        commission_per_share=Decimal("0"),
    )
    # Engine buys 100 shares of SPY @ 100 on day 2's open = $10000 worth.
    # Equity stays at $10000 since prices are constant.
    assert all(p.equity == Decimal("10000") for p in result.equity_curve)
    # One open trade.
    assert len(result.trades) == 1
    assert result.trades[0].ticker == "SPY"
    assert result.trades[0].exit_date is None  # still open at end


async def test_engine_records_summary_metrics() -> None:
    src = InMemoryMarketDataSource(
        market_code="US",
        bars=_build_constant_price_bars(
            ticker="SPY", n_days=10, open_price=100.0, close_price=100.0
        ),
    )
    result = await run_backtest(
        strategy=_BuyAndHoldSPY(),
        start=date(2025, 1, 6),
        end=date(2025, 1, 17),
        initial_equity=Decimal("10000"),
        market_data=src,
        slippage_bps=0.0,
        commission_per_share=Decimal("0"),
    )
    # Constant-price world: total_return = 0, Sharpe = 0 (no variance), max DD = 0.
    assert result.summary.total_return == pytest.approx(0.0)
    assert result.summary.max_drawdown == 0.0
    assert result.summary.sharpe == 0.0
    assert result.summary.final_equity == Decimal("10000")


async def test_engine_filters_cadence() -> None:
    """A WEEKLY_FRIDAY_CLOSE strategy ticks only on Fridays."""

    class _WeeklyHoldSPY(BaseStrategy):
        name = "weekly_hold_spy_test"
        markets = ["US"]
        cadence = Cadence.WEEKLY_FRIDAY_CLOSE
        universe = ["SPY"]
        lookback_bars = 1
        risk = RiskConfig()
        promotion_criteria = PromotionCriteria()

        ticks_seen: list[date] = []

        def generate_signals(
            self,
            asof: date,
            history: pd.DataFrame,
            current_positions: dict[str, Position],
        ) -> list[Signal]:
            self.__class__.ticks_seen.append(asof)
            return []

    src = InMemoryMarketDataSource(
        market_code="US",
        bars=_build_constant_price_bars(
            ticker="SPY",
            n_days=10,  # 2 weeks of B-days
            open_price=100.0,
            close_price=100.0,
        ),
    )
    _WeeklyHoldSPY.ticks_seen = []
    await run_backtest(
        strategy=_WeeklyHoldSPY(),
        start=date(2025, 1, 6),
        end=date(2025, 1, 17),
        initial_equity=Decimal("10000"),
        market_data=src,
        slippage_bps=0.0,
        commission_per_share=Decimal("0"),
    )
    # Fridays in the window: 2025-01-10 and 2025-01-17. The last-day tick
    # (01-17) is skipped because the engine can't fill at next-day open.
    assert _WeeklyHoldSPY.ticks_seen == [date(2025, 1, 10)]


async def test_engine_skips_signal_when_no_next_open() -> None:
    """If the strategy ticks on the LAST asof, there's no next day to fill —
    the engine records the equity point but does not crash."""
    src = InMemoryMarketDataSource(
        market_code="US",
        bars=_build_constant_price_bars(
            ticker="SPY", n_days=5, open_price=100.0, close_price=100.0
        ),
    )
    result = await run_backtest(
        strategy=_BuyAndHoldSPY(),
        start=date(2025, 1, 6),
        end=date(2025, 1, 10),
        initial_equity=Decimal("10000"),
        market_data=src,
        slippage_bps=0.0,
        commission_per_share=Decimal("0"),
    )
    # The last day's signal would try to fill on day 6 (doesn't exist).
    # Engine should not raise; the open trade stays open.
    assert len(result.equity_curve) == 5


async def test_engine_config_hash_is_deterministic() -> None:
    """Two runs with identical inputs produce the same config_hash."""
    src1 = InMemoryMarketDataSource(
        market_code="US",
        bars=_build_constant_price_bars(
            ticker="SPY", n_days=5, open_price=100.0, close_price=100.0
        ),
    )
    src2 = InMemoryMarketDataSource(
        market_code="US",
        bars=_build_constant_price_bars(
            ticker="SPY", n_days=5, open_price=100.0, close_price=100.0
        ),
    )
    common_args: dict[str, Any] = {
        "start": date(2025, 1, 6),
        "end": date(2025, 1, 10),
        "initial_equity": Decimal("10000"),
        "slippage_bps": 5.0,
        "commission_per_share": Decimal("0.005"),
    }
    r1 = await run_backtest(strategy=_BuyAndHoldSPY(), market_data=src1, **common_args)
    r2 = await run_backtest(strategy=_BuyAndHoldSPY(), market_data=src2, **common_args)
    assert r1.config_hash == r2.config_hash


@pytest.mark.parametrize(
    ("side", "qty", "price", "fee", "expected"),
    [
        ("buy", Decimal("10"), Decimal("100"), Decimal("1.5"), Decimal("-1001.5")),
        ("sell", Decimal("10"), Decimal("100"), Decimal("1.5"), Decimal("998.5")),
        ("buy", Decimal("0.5"), Decimal("123.45"), Decimal("0"), Decimal("-61.725")),
    ],
)
def test_backtest_cash_delta_matches_helper(
    side: str,
    qty: Decimal,
    price: Decimal,
    fee: Decimal,
    expected: Decimal,
) -> None:
    """Sanity: the helper used by live and by the backtest agrees on
    every case the backtest cares about."""
    assert compute_fill_cash_delta(side=side, qty=qty, price=price, fee=fee) == expected
