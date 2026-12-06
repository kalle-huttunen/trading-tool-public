"""dual_momentum_weekly — signal generation against known price fixtures.

Each fixture builds a wide MultiIndex DataFrame matching what the
scheduler / backtest engine will feed in. The test asserts the strategy
selects the right tickers and emits weights that sum to 1.0.

The Antonacci equity-curve regression (spec section 8's "Validation hook")
is in Plan 4 — it requires the backtest engine to run."""

from datetime import UTC, date, datetime
from decimal import Decimal
from typing import cast

import numpy as np
import pandas as pd
import pytest

from tradingtool.schemas import Exit, Position, TargetWeight
from tradingtool.strategies.dual_momentum_weekly import (
    BENCHMARK,
    FALLBACK,
    RISK_ON_TICKERS,
    DualMomentumWeekly,
)


def _position(ticker: str) -> Position:
    return Position(
        strategy_name="dual_momentum_weekly",
        market_code="US",
        mode="paper",
        ticker=ticker,
        qty=Decimal("5"),
        avg_cost=Decimal("100"),
        last_price=Decimal("100"),
        market_value=Decimal("500"),
        currency="USD",
        updated_at=datetime.now(UTC),
    )


# Lookback constant — must match the strategy's 6-month return window.
LOOKBACK = 126


def _build_history(returns_6m: dict[str, float], n_rows: int = 132) -> pd.DataFrame:
    """Construct a 132-row history that produces exactly the given
    6-month total returns at the final bar.

    For each ticker with target return r, close at row (n_rows - 1 - LOOKBACK)
    is 100 and close at the last row is 100 * (1 + r). Intermediate prices
    are linearly interpolated; values before the start anchor stay at 100.
    """
    index = pd.date_range(date(2025, 1, 1), periods=n_rows, freq="B")
    frames: dict[tuple[str, str], pd.Series] = {}
    for ticker, target_return in returns_6m.items():
        start_idx = n_rows - 1 - LOOKBACK
        end_idx = n_rows - 1
        start_price = 100.0
        end_price = 100.0 * (1.0 + target_return)
        closes = np.full(n_rows, start_price, dtype=float)
        if end_idx > start_idx:
            ramp = np.linspace(start_price, end_price, end_idx - start_idx + 1)
            closes[start_idx : end_idx + 1] = ramp
        else:
            closes[end_idx] = end_price
        frames[(ticker, "close")] = pd.Series(closes, index=index, dtype=float)
    df = pd.DataFrame(frames)
    df.columns = pd.MultiIndex.from_tuples(list(df.columns), names=["ticker", "field"])
    return df


def test_strategy_metadata_matches_spec() -> None:
    """Spec section 8: universe = 8 tickers, cadence = WEEKLY_FRIDAY_CLOSE."""
    assert set(DualMomentumWeekly.universe) == {
        "SPY",
        "QQQ",
        "EFA",
        "EEM",
        "IWM",
        "GLD",
        "TLT",
        "SHY",
    }
    assert DualMomentumWeekly.cadence.value == "weekly_friday_close"
    assert DualMomentumWeekly.name == "dual_momentum_weekly"
    assert DualMomentumWeekly.markets == ["US"]
    assert DualMomentumWeekly.lookback_bars == 132


def test_risk_on_set_excludes_benchmark_and_fallback() -> None:
    """SHY is the benchmark; TLT is the defensive fallback. Neither
    participates in the 'top 2 risk-on' ranking."""
    assert BENCHMARK == "SHY"
    assert FALLBACK == "TLT"
    assert BENCHMARK not in RISK_ON_TICKERS
    assert FALLBACK not in RISK_ON_TICKERS
    assert set(RISK_ON_TICKERS) == {"SPY", "QQQ", "EFA", "EEM", "IWM", "GLD"}


def test_picks_top_two_when_risk_on_beats_benchmark() -> None:
    """SPY +10%, QQQ +8%, all others < SHY +2% → top 2 risk-on = SPY + QQQ."""
    history = _build_history(
        {
            "SPY": 0.10,
            "QQQ": 0.08,
            "EFA": 0.01,
            "EEM": 0.00,
            "IWM": -0.05,
            "GLD": 0.015,
            "SHY": 0.02,
            "TLT": -0.01,
        }
    )
    s = DualMomentumWeekly()
    sigs = s.generate_signals(asof=date(2025, 7, 4), history=history, current_positions={})
    assert len(sigs) == 2
    weights = [cast(TargetWeight, sig) for sig in sigs]
    by_ticker = {sig.ticker: sig for sig in weights}
    assert set(by_ticker) == {"SPY", "QQQ"}
    assert by_ticker["SPY"].weight == pytest.approx(0.5)
    assert by_ticker["QQQ"].weight == pytest.approx(0.5)
    assert sum(sig.weight for sig in weights) == pytest.approx(1.0)


def test_falls_back_to_tlt_when_nothing_beats_benchmark() -> None:
    """All risk-on returns ≤ SHY's → emit TargetWeight(TLT, 1.0)."""
    history = _build_history(
        {
            "SPY": -0.02,
            "QQQ": -0.01,
            "EFA": -0.05,
            "EEM": -0.10,
            "IWM": -0.08,
            "GLD": 0.00,
            "SHY": 0.01,  # benchmark is positive; everything risk-on is below
            "TLT": -0.03,
        }
    )
    s = DualMomentumWeekly()
    sigs = s.generate_signals(asof=date(2025, 7, 4), history=history, current_positions={})
    assert len(sigs) == 1
    assert sigs[0] == TargetWeight(ticker="TLT", weight=1.0)


def test_top_performer_exactly_equal_to_benchmark_falls_back() -> None:
    """Strict greater-than threshold per spec ('beats SHY's 6-month
    return'). A tie goes to the defensive fallback."""
    history = _build_history(
        {
            "SPY": 0.05,
            "QQQ": 0.04,
            "EFA": 0.03,
            "EEM": 0.02,
            "IWM": 0.01,
            "GLD": 0.00,
            "SHY": 0.05,  # ties the leader exactly
            "TLT": -0.01,
        }
    )
    s = DualMomentumWeekly()
    sigs = s.generate_signals(asof=date(2025, 7, 4), history=history, current_positions={})
    assert sigs == [TargetWeight(ticker="TLT", weight=1.0)]


def test_insufficient_history_raises() -> None:
    """If lookback_bars worth of history isn't provided, the strategy
    must fail loudly (spec rule 12). Silently returning [] would hide
    a scheduler bug."""
    n_rows = 10  # << LOOKBACK; the strategy must reject this
    index = pd.date_range(date(2025, 1, 1), periods=n_rows, freq="B")
    tickers = ["SPY", "QQQ", "EFA", "EEM", "IWM", "GLD", "TLT", "SHY"]
    frames: dict[tuple[str, str], pd.Series] = {
        (t, "close"): pd.Series(np.full(n_rows, 100.0), index=index, dtype=float) for t in tickers
    }
    short_history = pd.DataFrame(frames)
    short_history.columns = pd.MultiIndex.from_tuples(
        list(short_history.columns), names=["ticker", "field"]
    )
    s = DualMomentumWeekly()
    with pytest.raises(ValueError, match="insufficient"):
        s.generate_signals(asof=date(2025, 7, 4), history=short_history, current_positions={})


def test_strategy_is_registered_under_its_name() -> None:
    """Auto-discovery + the @register_strategy decorator together mean
    importing the strategies package makes dual_momentum_weekly retrievable."""
    from tradingtool.strategies import get_strategy

    cls = get_strategy("dual_momentum_weekly")
    assert cls is DualMomentumWeekly


def test_emits_exits_for_held_tickers_that_fall_out_of_top_two() -> None:
    """Previously held SPY + QQQ; new top-2 is EFA + EEM. The strategy must
    emit Exit(SPY) + Exit(QQQ) — the engine does NOT auto-exit held tickers
    that aren't in the new signal list (see execution_engine.py docstring
    on `_targets_to_proposed_orders`), so without explicit Exits the
    strategy would accumulate positions across weekly rebalances and blow
    through its gross exposure cap."""
    history = _build_history(
        {
            "SPY": -0.02,
            "QQQ": -0.01,
            "EFA": 0.10,
            "EEM": 0.08,
            "IWM": 0.01,
            "GLD": 0.00,
            "SHY": 0.02,  # EFA's +10% beats SHY's +2%
            "TLT": -0.01,
        }
    )
    held = {t: _position(t) for t in ("SPY", "QQQ")}
    s = DualMomentumWeekly()
    sigs = s.generate_signals(asof=date(2025, 7, 4), history=history, current_positions=held)
    exit_tickers = {sig.ticker for sig in sigs if isinstance(sig, Exit)}
    target_tickers = {sig.ticker for sig in sigs if isinstance(sig, TargetWeight)}
    assert exit_tickers == {"SPY", "QQQ"}
    assert target_tickers == {"EFA", "EEM"}


def test_exits_old_picks_when_transitioning_to_defensive() -> None:
    """Was risk-on holding SPY + QQQ; new state is defensive → emit
    Exit(SPY) + Exit(QQQ) + TargetWeight(TLT, 1.0)."""
    history = _build_history(
        {
            "SPY": -0.02,
            "QQQ": -0.01,
            "EFA": -0.05,
            "EEM": -0.10,
            "IWM": -0.08,
            "GLD": 0.00,
            "SHY": 0.01,
            "TLT": -0.03,
        }
    )
    held = {t: _position(t) for t in ("SPY", "QQQ")}
    s = DualMomentumWeekly()
    sigs = s.generate_signals(asof=date(2025, 7, 4), history=history, current_positions=held)
    exit_tickers = {sig.ticker for sig in sigs if isinstance(sig, Exit)}
    target_tickers = {sig.ticker for sig in sigs if isinstance(sig, TargetWeight)}
    assert exit_tickers == {"SPY", "QQQ"}
    assert target_tickers == {"TLT"}


def test_exits_tlt_when_transitioning_from_defensive_to_risk_on() -> None:
    """Was defensive holding TLT; new state is risk-on → emit Exit(TLT)
    and the new top-2 TargetWeights."""
    history = _build_history(
        {
            "SPY": 0.10,
            "QQQ": 0.08,
            "EFA": 0.01,
            "EEM": 0.00,
            "IWM": -0.05,
            "GLD": 0.015,
            "SHY": 0.02,
            "TLT": -0.01,
        }
    )
    held = {"TLT": _position("TLT")}
    s = DualMomentumWeekly()
    sigs = s.generate_signals(asof=date(2025, 7, 4), history=history, current_positions=held)
    exit_tickers = {sig.ticker for sig in sigs if isinstance(sig, Exit)}
    target_tickers = {sig.ticker for sig in sigs if isinstance(sig, TargetWeight)}
    assert exit_tickers == {"TLT"}
    assert target_tickers == {"SPY", "QQQ"}


def test_no_exits_when_picks_unchanged() -> None:
    """Holding the same top-2 → no Exit signals (only the rebalance targets)."""
    history = _build_history(
        {
            "SPY": 0.10,
            "QQQ": 0.08,
            "EFA": 0.01,
            "EEM": 0.00,
            "IWM": -0.05,
            "GLD": 0.015,
            "SHY": 0.02,
            "TLT": -0.01,
        }
    )
    held = {t: _position(t) for t in ("SPY", "QQQ")}
    s = DualMomentumWeekly()
    sigs = s.generate_signals(asof=date(2025, 7, 4), history=history, current_positions=held)
    assert not any(isinstance(sig, Exit) for sig in sigs)
