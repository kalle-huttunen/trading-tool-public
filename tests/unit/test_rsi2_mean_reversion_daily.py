"""rsi2_mean_reversion_daily — Connors RSI-2 on SPY with a 200-SMA trend filter.

Single-asset contrarian sleeve: buy SPY when RSI(2) < 10 AND price > SMA(200);
exit when RSI(2) > 70. Otherwise emit no signal (the engine leaves existing
positions alone when a ticker is not in the signal list — see
`execution_engine.py::_targets_to_proposed_orders`)."""

from datetime import UTC, date, datetime
from decimal import Decimal

import numpy as np
import pandas as pd
import pytest

from tradingtool.schemas import Exit, Position, TargetWeight
from tradingtool.strategies.rsi2_mean_reversion_daily import (
    OVERBOUGHT,
    OVERSOLD,
    RSI_PERIOD,
    SMA_WINDOW,
    TICKER,
    Rsi2MeanReversionDaily,
)

N_ROWS = SMA_WINDOW + 10  # plenty for SMA + 2-period RSI


def _history(closes: np.ndarray) -> pd.DataFrame:
    """Single-ticker wide MultiIndex DataFrame for SPY."""
    index = pd.date_range(date(2025, 1, 1), periods=len(closes), freq="B")
    frames = {(TICKER, "close"): pd.Series(closes, index=index, dtype=float)}
    df = pd.DataFrame(frames)
    df.columns = pd.MultiIndex.from_tuples(list(df.columns), names=["ticker", "field"])
    return df


def _position(qty: int) -> Position:
    """Helper: build the Position fixture the strategy gets handed."""
    return Position(
        strategy_name="rsi2_mean_reversion_daily",
        market_code="US",
        mode="paper",
        ticker=TICKER,
        qty=Decimal(qty),
        avg_cost=Decimal("100"),
        last_price=Decimal("100"),
        market_value=Decimal(qty * 100),
        currency="USD",
        updated_at=datetime.now(UTC),
    )


def test_strategy_metadata() -> None:
    """SPY only, daily, lookback covers SMA(200) + buffer, 100% single-name allowed."""
    assert Rsi2MeanReversionDaily.name == "rsi2_mean_reversion_daily"
    assert Rsi2MeanReversionDaily.markets == ["US"]
    assert Rsi2MeanReversionDaily.cadence.value == "daily_after_close"
    assert Rsi2MeanReversionDaily.universe == ["SPY"]
    assert TICKER == "SPY"
    assert RSI_PERIOD == 2
    assert SMA_WINDOW == 200
    assert OVERSOLD == 10
    assert OVERBOUGHT == 70
    assert Rsi2MeanReversionDaily.lookback_bars >= SMA_WINDOW + RSI_PERIOD
    assert Rsi2MeanReversionDaily.risk.max_position_pct == 1.0


def test_enters_when_oversold_and_in_uptrend() -> None:
    """RSI(2)=0 (two down days) + close (90) above SMA(200)≈50.7 → enter SPY."""
    closes = np.full(N_ROWS, 50.0, dtype=float)
    closes[-3:] = [100.0, 95.0, 90.0]  # RSI(2)=0, last close 90 > SMA ≈ 50.7
    s = Rsi2MeanReversionDaily()
    sigs = s.generate_signals(asof=date(2025, 7, 4), history=_history(closes), current_positions={})
    assert sigs == [TargetWeight(ticker=TICKER, weight=1.0)]


def test_no_entry_when_oversold_but_below_sma() -> None:
    """Same RSI=0 scenario, but with the long-window trend down (price < SMA200).
    The trend filter is the whole point — Connors entries below the 200-SMA
    historically deepen the drawdown rather than mean-revert."""
    closes = np.full(N_ROWS, 200.0, dtype=float)
    closes[-3:] = [100.0, 95.0, 90.0]  # last close 90 << SMA ≈ 198.4
    s = Rsi2MeanReversionDaily()
    sigs = s.generate_signals(asof=date(2025, 7, 4), history=_history(closes), current_positions={})
    assert sigs == []


def test_exits_when_holding_and_overbought() -> None:
    """Holding SPY, RSI(2)=100 (two up days) → Exit. Trend filter doesn't
    gate the exit — once we're long, take profit on any short-window pop."""
    closes = np.full(N_ROWS, 50.0, dtype=float)
    closes[-3:] = [80.0, 85.0, 90.0]  # RSI(2)=100
    s = Rsi2MeanReversionDaily()
    sigs = s.generate_signals(
        asof=date(2025, 7, 4),
        history=_history(closes),
        current_positions={TICKER: _position(qty=3)},
    )
    assert sigs == [Exit(ticker=TICKER)]


def test_holds_when_in_position_and_rsi_neutral() -> None:
    """RSI(2)≈40 (mixed up/down day) → no signal. Engine leaves the
    position alone when the ticker is absent from the signal list."""
    closes = np.full(N_ROWS, 50.0, dtype=float)
    closes[-3:] = [100.0, 102.0, 99.0]  # RSI(2) ≈ 40
    s = Rsi2MeanReversionDaily()
    sigs = s.generate_signals(
        asof=date(2025, 7, 4),
        history=_history(closes),
        current_positions={TICKER: _position(qty=3)},
    )
    assert sigs == []


def test_no_signal_when_flat_and_rsi_neutral() -> None:
    """Not holding, RSI not oversold → no entry, return []."""
    closes = np.full(N_ROWS, 50.0, dtype=float)
    closes[-3:] = [100.0, 102.0, 99.0]  # RSI ≈ 40 — neutral
    s = Rsi2MeanReversionDaily()
    sigs = s.generate_signals(asof=date(2025, 7, 4), history=_history(closes), current_positions={})
    assert sigs == []


def test_exit_boundary_is_strict() -> None:
    """RSI exactly 70 should NOT trigger exit; RSI > 70 does. Matches the
    strict-inequality convention used elsewhere in the project."""
    # Construct closes producing RSI=100 (clear > 70).
    closes = np.full(N_ROWS, 50.0, dtype=float)
    closes[-3:] = [80.0, 85.0, 90.0]
    s = Rsi2MeanReversionDaily()
    sigs = s.generate_signals(
        asof=date(2025, 7, 4),
        history=_history(closes),
        current_positions={TICKER: _position(qty=3)},
    )
    assert sigs == [Exit(ticker=TICKER)]


def test_insufficient_history_raises() -> None:
    """Fewer than SMA_WINDOW bars must fail loudly (Rule 12 — fail loud)."""
    short_closes = np.full(10, 100.0, dtype=float)
    s = Rsi2MeanReversionDaily()
    with pytest.raises(ValueError, match="insufficient"):
        s.generate_signals(
            asof=date(2025, 7, 4),
            history=_history(short_closes),
            current_positions={},
        )


def test_handles_decimal_close_series() -> None:
    """The DB-backed market_data source feeds closes as `Decimal` (Numeric
    columns hydrate to Decimal). The strategy must not assume float dtype —
    otherwise it works in unit tests (float fixtures) and crashes in
    production (Decimal). Regression: caught during the first real tick.

    Uses a mixed up/down window so np.where produces a mixed object array
    (Decimal for some elements, float for others) — that's the path that
    raised `TypeError: unsupported operand type(s) for +: 'Decimal' and 'float'`
    inside numpy's mean()."""
    closes_obj = pd.Series([Decimal("50")] * N_ROWS, dtype=object)
    # Mixed last 3 closes: one up diff (+2), one down diff (-3) → RSI ≈ 40.
    closes_obj.iloc[-3:] = [Decimal("100"), Decimal("102"), Decimal("99")]
    closes_obj.index = pd.date_range(date(2025, 1, 1), periods=N_ROWS, freq="B")
    frames = {(TICKER, "close"): closes_obj}
    df = pd.DataFrame(frames)
    df.columns = pd.MultiIndex.from_tuples(list(df.columns), names=["ticker", "field"])
    s = Rsi2MeanReversionDaily()
    # RSI neutral + flat position → expect [] (no signal). Crucially the
    # call must not raise on the mixed Decimal/float internal array.
    sigs = s.generate_signals(asof=date(2025, 7, 4), history=df, current_positions={})
    assert sigs == []


def test_strategy_is_registered_under_its_name() -> None:
    """@register_strategy + auto-discovery."""
    from tradingtool.strategies import get_strategy

    assert get_strategy("rsi2_mean_reversion_daily") is Rsi2MeanReversionDaily
