"""Strategy base value objects + ABC.

Cadence is a StrEnum so it serializes cleanly to JSONB (strategies.config /
strategies.promotion_criteria). RiskConfig + PromotionCriteria are frozen
Pydantic models so they can be safely shared across threads / serialized
into strategy_promotion_log.criteria_snapshot.
"""

from decimal import Decimal

import pytest
from pydantic import ValidationError

from tradingtool.strategies.base import (
    Cadence,
    PromotionCriteria,
    RiskConfig,
)


def test_cadence_values_match_spec() -> None:
    """Spec section 7 names exactly these four cadences. New cadences
    are an explicit design decision; this test guards against typos."""
    assert {c.value for c in Cadence} == {
        "daily_after_close",
        "weekly_friday_close",
        "monthly_first_bday",
        "intraday_15min",
    }


def test_cadence_is_str() -> None:
    """StrEnum membership: Cadence values equal their string form so they
    JSON-serialize without a custom encoder."""
    assert Cadence.WEEKLY_FRIDAY_CLOSE == "weekly_friday_close"
    assert isinstance(Cadence.WEEKLY_FRIDAY_CLOSE, str)


def test_risk_config_defaults_match_spec() -> None:
    """Spec section 7.1 defaults. Changing these is a deliberate decision;
    this test catches accidental drift."""
    r = RiskConfig()
    assert r.max_position_pct == 0.25
    assert r.max_sector_pct == 0.50
    assert r.max_gross_exposure == 1.0
    assert r.max_daily_loss_pct == 0.03


def test_risk_config_is_frozen() -> None:
    """Risk caps are part of the promotion audit. They must not be
    mutated after a strategy instance is constructed."""
    r = RiskConfig()
    with pytest.raises(ValidationError):
        r.max_position_pct = 0.5  # type: ignore[misc]


def test_risk_config_rejects_negative_caps() -> None:
    """A negative cap would silently allow unbounded exposure."""
    with pytest.raises(ValidationError):
        RiskConfig(max_position_pct=-0.1)


def test_risk_config_rejects_gt_one_position_pct() -> None:
    """max_position_pct is a fraction; >1.0 would mean over-allocating
    to a single name, which the execution engine couldn't honor."""
    with pytest.raises(ValidationError):
        RiskConfig(max_position_pct=1.5)


def test_promotion_criteria_defaults_match_spec() -> None:
    """Spec section 7.2 defaults — these are the thresholds a strategy
    must clear before paper → live promotion is enabled."""
    p = PromotionCriteria()
    assert p.min_paper_days == 90
    assert p.min_sharpe == 1.0
    assert p.max_drawdown == 0.15
    assert p.min_signal_match == 0.95
    assert p.max_paper_vs_backtest_pnl_drift == 0.20


def test_promotion_criteria_serializes_to_dict() -> None:
    """Serialization shape is what gets written to
    strategy_promotion_log.criteria_snapshot. Stable keys matter."""
    p = PromotionCriteria(min_sharpe=Decimal("1.5"))  # type: ignore[arg-type]
    # Pydantic coerces Decimal→float for plain float fields; the test
    # documents that coercion happens (so the JSONB column always sees floats).
    assert p.model_dump() == {
        "min_paper_days": 90,
        "min_sharpe": 1.5,
        "max_drawdown": 0.15,
        "min_signal_match": 0.95,
        "max_paper_vs_backtest_pnl_drift": 0.20,
    }


# ============================================================================
# BaseStrategy ABC tests
# ============================================================================
from datetime import date  # noqa: E402

import pandas as pd  # noqa: E402

from tradingtool.schemas import Position, Signal, TargetWeight  # noqa: E402
from tradingtool.strategies.base import BaseStrategy  # noqa: E402


class _ConcreteStrategy(BaseStrategy):
    """Minimal concrete strategy for ABC behavior tests."""

    name = "test_strategy"
    markets = ["US"]
    cadence = Cadence.WEEKLY_FRIDAY_CLOSE
    universe = ["SPY", "QQQ"]
    lookback_bars = 10
    risk = RiskConfig()
    promotion_criteria = PromotionCriteria()

    def generate_signals(
        self,
        asof: date,
        history: pd.DataFrame,
        current_positions: dict[str, Position],
    ) -> list[Signal]:
        return [TargetWeight(ticker="SPY", weight=0.5)]


def test_base_strategy_cannot_be_instantiated() -> None:
    """ABC enforcement — `BaseStrategy` itself has no generate_signals."""
    with pytest.raises(TypeError, match="abstract"):
        BaseStrategy()  # type: ignore[abstract]


def test_subclass_must_implement_generate_signals() -> None:
    """A subclass that forgets generate_signals can't be instantiated."""

    class _Incomplete(BaseStrategy):
        name = "incomplete"
        markets = ["US"]
        cadence = Cadence.DAILY_AFTER_CLOSE
        universe = ["SPY"]
        lookback_bars = 5
        risk = RiskConfig()
        promotion_criteria = PromotionCriteria()

    with pytest.raises(TypeError, match="abstract"):
        _Incomplete()  # type: ignore[abstract]


def test_concrete_strategy_constructs_and_runs() -> None:
    s = _ConcreteStrategy()
    sigs = s.generate_signals(
        asof=date(2025, 6, 6),
        history=pd.DataFrame(),
        current_positions={},
    )
    assert sigs == [TargetWeight(ticker="SPY", weight=0.5)]


def test_concrete_strategy_metadata_is_accessible() -> None:
    """Class-level metadata is what auto-discovery (Task 4) and onboarding
    (Task 7) read. Lock the access shape: read from the class, not the instance."""
    assert _ConcreteStrategy.name == "test_strategy"
    assert _ConcreteStrategy.markets == ["US"]
    assert _ConcreteStrategy.cadence == Cadence.WEEKLY_FRIDAY_CLOSE
    assert _ConcreteStrategy.universe == ["SPY", "QQQ"]
    assert _ConcreteStrategy.lookback_bars == 10
    assert isinstance(_ConcreteStrategy.risk, RiskConfig)
    assert isinstance(_ConcreteStrategy.promotion_criteria, PromotionCriteria)
