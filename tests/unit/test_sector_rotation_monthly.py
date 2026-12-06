"""sector_rotation_monthly — monthly top-3 of 11 SPDR sector ETFs by 3m return.

Rotation requires explicit Exit signals for held sectors that drop out of the
new top-3 — the engine does NOT auto-exit held-but-not-targeted tickers
(execution_engine.py::_targets_to_proposed_orders docstring)."""

from datetime import UTC, date, datetime
from decimal import Decimal

import numpy as np
import pandas as pd
import pytest

from tradingtool.schemas import Exit, Position, TargetWeight
from tradingtool.strategies.sector_rotation_monthly import (
    LOOKBACK_DAYS,
    SECTORS,
    TOP_N,
    SectorRotationMonthly,
)

# Match the strategy's lookback so fixtures align.
N_ROWS = LOOKBACK_DAYS + 10


def _build_history(returns_3m: dict[str, float]) -> pd.DataFrame:
    """Construct an N_ROWS history where each ticker hits its target 3m return.

    Same linear-ramp trick as test_dual_momentum_weekly: close at the
    anchor bar is 100, close at the last bar is 100*(1+r), prices in between
    interpolate, earlier prices stay at 100."""
    index = pd.date_range(date(2025, 1, 1), periods=N_ROWS, freq="B")
    frames: dict[tuple[str, str], pd.Series] = {}
    for ticker, target_return in returns_3m.items():
        start_idx = N_ROWS - 1 - LOOKBACK_DAYS
        end_idx = N_ROWS - 1
        closes = np.full(N_ROWS, 100.0, dtype=float)
        ramp = np.linspace(100.0, 100.0 * (1.0 + target_return), end_idx - start_idx + 1)
        closes[start_idx : end_idx + 1] = ramp
        frames[(ticker, "close")] = pd.Series(closes, index=index, dtype=float)
    df = pd.DataFrame(frames)
    df.columns = pd.MultiIndex.from_tuples(list(df.columns), names=["ticker", "field"])
    return df


def _position(ticker: str, qty: int = 5) -> Position:
    return Position(
        strategy_name="sector_rotation_monthly",
        market_code="US",
        mode="paper",
        ticker=ticker,
        qty=Decimal(qty),
        avg_cost=Decimal("100"),
        last_price=Decimal("100"),
        market_value=Decimal(qty * 100),
        currency="USD",
        updated_at=datetime.now(UTC),
    )


def test_strategy_metadata() -> None:
    """11 SPDR sectors, monthly cadence, top-3 with equal weight."""
    assert SectorRotationMonthly.name == "sector_rotation_monthly"
    assert SectorRotationMonthly.markets == ["US"]
    assert SectorRotationMonthly.cadence.value == "monthly_first_bday"
    assert SectorRotationMonthly.universe == list(SECTORS)
    assert TOP_N == 3
    assert set(SECTORS) == {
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
    assert LOOKBACK_DAYS == 63  # 3 months ≈ 63 trading days
    assert SectorRotationMonthly.lookback_bars >= LOOKBACK_DAYS
    # 1/3 weighting needs at least 0.34 cap; leaves headroom for drift.
    assert SectorRotationMonthly.risk.max_position_pct >= 1.0 / TOP_N


def _all_sectors_zero_except(top: dict[str, float]) -> dict[str, float]:
    """Helper: zero return for sectors not named in `top`."""
    out = dict.fromkeys(SECTORS, 0.0)
    out.update(top)
    return out


def test_picks_top_3_when_flat() -> None:
    """Not holding anything → 3 TargetWeights at 1/3 each, no Exits.
    XLK +10, XLF +8, XLY +6 lead; rest are flat → top-3 = {XLK, XLF, XLY}."""
    history = _build_history(_all_sectors_zero_except({"XLK": 0.10, "XLF": 0.08, "XLY": 0.06}))
    s = SectorRotationMonthly()
    sigs = s.generate_signals(asof=date(2025, 7, 1), history=history, current_positions={})
    target_tickers = {sig.ticker for sig in sigs if isinstance(sig, TargetWeight)}
    assert target_tickers == {"XLK", "XLF", "XLY"}
    target_weights = [sig.weight for sig in sigs if isinstance(sig, TargetWeight)]
    assert all(w == pytest.approx(1.0 / 3) for w in target_weights)
    assert not any(isinstance(sig, Exit) for sig in sigs)


def test_holds_when_top_3_unchanged() -> None:
    """Already holding the new top-3 → 3 TargetWeights, no Exits.
    (Engine reduces zero-delta orders to no-ops, but the strategy emits intent
    so the rebalance still works if weights have drifted.)"""
    history = _build_history(_all_sectors_zero_except({"XLK": 0.10, "XLF": 0.08, "XLY": 0.06}))
    held = {t: _position(t) for t in ("XLK", "XLF", "XLY")}
    s = SectorRotationMonthly()
    sigs = s.generate_signals(asof=date(2025, 7, 1), history=history, current_positions=held)
    assert not any(isinstance(sig, Exit) for sig in sigs)
    target_tickers = {sig.ticker for sig in sigs if isinstance(sig, TargetWeight)}
    assert target_tickers == {"XLK", "XLF", "XLY"}


def test_full_rotation_emits_three_exits_and_three_entries() -> None:
    """All previously held sectors fall out of the new top-3."""
    history = _build_history(_all_sectors_zero_except({"XLE": 0.15, "XLV": 0.12, "XLB": 0.10}))
    held = {t: _position(t) for t in ("XLK", "XLF", "XLY")}  # all dropped from top 3
    s = SectorRotationMonthly()
    sigs = s.generate_signals(asof=date(2025, 7, 1), history=history, current_positions=held)
    exit_tickers = {sig.ticker for sig in sigs if isinstance(sig, Exit)}
    target_tickers = {sig.ticker for sig in sigs if isinstance(sig, TargetWeight)}
    assert exit_tickers == {"XLK", "XLF", "XLY"}
    assert target_tickers == {"XLE", "XLV", "XLB"}


def test_partial_rotation_emits_one_exit() -> None:
    """Only 1 of the 3 held sectors falls out."""
    history = _build_history(_all_sectors_zero_except({"XLK": 0.10, "XLF": 0.08, "XLE": 0.07}))
    held = {t: _position(t) for t in ("XLK", "XLF", "XLY")}  # XLY drops out
    s = SectorRotationMonthly()
    sigs = s.generate_signals(asof=date(2025, 7, 1), history=history, current_positions=held)
    exit_tickers = {sig.ticker for sig in sigs if isinstance(sig, Exit)}
    target_tickers = {sig.ticker for sig in sigs if isinstance(sig, TargetWeight)}
    assert exit_tickers == {"XLY"}
    assert target_tickers == {"XLK", "XLF", "XLE"}


def test_no_exits_for_unrelated_holdings() -> None:
    """Sanity: an Exit is only emitted for tickers we actually hold.
    If we hold XLY but XLY is in the new top-3, no Exit even though
    other sectors (not held) are not in the top-3."""
    history = _build_history(_all_sectors_zero_except({"XLK": 0.10, "XLF": 0.08, "XLY": 0.06}))
    held = {"XLY": _position("XLY")}  # XLY stays in top-3
    s = SectorRotationMonthly()
    sigs = s.generate_signals(asof=date(2025, 7, 1), history=history, current_positions=held)
    assert not any(isinstance(sig, Exit) for sig in sigs)


def test_insufficient_history_raises() -> None:
    """Fewer than LOOKBACK_DAYS bars must fail loudly (Rule 12)."""
    index = pd.date_range(date(2025, 1, 1), periods=10, freq="B")
    frames: dict[tuple[str, str], pd.Series] = {
        (t, "close"): pd.Series(np.full(10, 100.0), index=index, dtype=float) for t in SECTORS
    }
    short = pd.DataFrame(frames)
    short.columns = pd.MultiIndex.from_tuples(list(short.columns), names=["ticker", "field"])
    s = SectorRotationMonthly()
    with pytest.raises(ValueError, match="insufficient"):
        s.generate_signals(asof=date(2025, 7, 1), history=short, current_positions={})


def test_strategy_is_registered_under_its_name() -> None:
    from tradingtool.strategies import get_strategy

    assert get_strategy("sector_rotation_monthly") is SectorRotationMonthly
