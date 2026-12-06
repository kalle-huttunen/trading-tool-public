"""Strategy registry + auto-discovery.

Isolation: an autouse fixture snapshots the registry before each test
and restores it after. Production-time registrations (dual_momentum_weekly)
remain visible during each test; test-only registrations roll back on
teardown. We don't clear-and-rediscover because importlib's module cache
makes re-imports no-ops — the only way to repopulate after a clear would
be to nuke sys.modules, which is fragile."""

from collections.abc import Generator
from datetime import date

import pandas as pd
import pytest

from tradingtool.schemas import Position, Signal, TargetWeight
from tradingtool.strategies import (
    _REGISTRY,
    DuplicateStrategyError,
    UnknownStrategyError,
    get_strategy,
    list_strategies,
    register_strategy,
)
from tradingtool.strategies.base import (
    BaseStrategy,
    Cadence,
    PromotionCriteria,
    RiskConfig,
)


def _make_strategy_class(name: str) -> type[BaseStrategy]:
    """Factory: produce a unique concrete strategy class for a test.

    Uses `type()` so every ClassVar (including `name`) is set in the
    class dict before `register_strategy` runs — which is required
    because the decorator inspects `cls.name` at decoration time.
    """
    cls = type(
        f"_Strategy_{name}",
        (BaseStrategy,),
        {
            "name": name,
            "markets": ["US"],
            "cadence": Cadence.DAILY_AFTER_CLOSE,
            "universe": ["SPY"],
            "lookback_bars": 5,
            "risk": RiskConfig(),
            "promotion_criteria": PromotionCriteria(),
            "generate_signals": lambda self, asof, history, positions: [
                TargetWeight(ticker="SPY", weight=1.0)
            ],
            # Clear the ABC's abstract marker so the class is instantiable.
            "__abstractmethods__": frozenset(),
        },
    )
    return register_strategy(cls)


@pytest.fixture(autouse=True)
def _isolate_registry() -> Generator[None]:
    """Snapshot the registry before each test and restore it after.

    Why not just clear? `importlib.import_module` is a no-op for modules
    already in sys.modules — so clearing the registry mid-session can't
    be undone by re-running `_discover_strategies`. Snapshot-and-restore
    preserves the production-time registrations (dual_momentum_weekly)
    across tests while still rolling back test-only registrations on
    teardown.
    """
    snapshot = dict(_REGISTRY)
    yield
    _REGISTRY.clear()
    _REGISTRY.update(snapshot)


def test_register_then_get_roundtrip() -> None:
    """Happy path — decorator records the class; get_strategy returns it."""

    @register_strategy
    class _MyStrategy(BaseStrategy):
        name = "my_strategy"
        markets = ["US"]
        cadence = Cadence.DAILY_AFTER_CLOSE
        universe = ["SPY"]
        lookback_bars = 5
        risk = RiskConfig()
        promotion_criteria = PromotionCriteria()

        def generate_signals(
            self,
            asof: date,
            history: pd.DataFrame,
            current_positions: dict[str, Position],
        ) -> list[Signal]:
            return []

    cls = get_strategy("my_strategy")
    assert cls is _MyStrategy
    assert "my_strategy" in {s.name for s in list_strategies()}


def test_register_returns_the_class_unchanged() -> None:
    """The decorator must not wrap or replace the class — callers continue
    to reference it by its original symbol."""

    @register_strategy
    class _S(BaseStrategy):
        name = "passthrough"
        markets = ["US"]
        cadence = Cadence.DAILY_AFTER_CLOSE
        universe = ["SPY"]
        lookback_bars = 1
        risk = RiskConfig()
        promotion_criteria = PromotionCriteria()

        def generate_signals(self, asof, history, current_positions):  # type: ignore[no-untyped-def]
            return []

    assert _S.name == "passthrough"
    assert issubclass(_S, BaseStrategy)


def test_duplicate_name_raises() -> None:
    """Two strategies declaring the same `name` is a configuration bug —
    crashing at import time is the right behavior."""
    _make_strategy_class("duplicate")
    with pytest.raises(DuplicateStrategyError) as excinfo:
        _make_strategy_class("duplicate")
    assert "duplicate" in str(excinfo.value)


def test_get_unknown_strategy_raises() -> None:
    """Asking for a strategy that wasn't registered must surface clearly
    (not return None) so callers don't accidentally None-propagate."""
    with pytest.raises(UnknownStrategyError) as excinfo:
        get_strategy("never_registered")
    assert "never_registered" in str(excinfo.value)


def test_list_strategies_returns_classes_not_instances() -> None:
    """Caller invokes `cls()` to instantiate. Returning instances would
    leak per-instance state (there is none in v1, but it's the wrong shape)."""
    a = _make_strategy_class("list_a")
    b = _make_strategy_class("list_b")
    cls_list = list_strategies()
    # The production registry (set up at first import) also contains
    # dual_momentum_weekly; assert ours are present rather than "only".
    assert a in cls_list
    assert b in cls_list
    for cls in cls_list:
        assert isinstance(cls, type)
        assert issubclass(cls, BaseStrategy)


def test_register_strategy_requires_name() -> None:
    """A class with no `name` attribute can't be registered — the decorator
    catches the missing attribute, not a downstream KeyError."""

    class _Nameless(BaseStrategy):
        markets = ["US"]
        cadence = Cadence.DAILY_AFTER_CLOSE
        universe = ["SPY"]
        lookback_bars = 5
        risk = RiskConfig()
        promotion_criteria = PromotionCriteria()

        def generate_signals(self, asof, history, current_positions):  # type: ignore[no-untyped-def]
            return []

    with pytest.raises(AttributeError, match="name"):
        register_strategy(_Nameless)


def test_auto_discovery_picks_up_dual_momentum_weekly() -> None:
    """Integration: importing the strategies package triggers a walk that
    imports every non-underscored module. The production registry (set
    up at first import) already includes dual_momentum_weekly."""
    names = {s.name for s in list_strategies()}
    assert "dual_momentum_weekly" in names
