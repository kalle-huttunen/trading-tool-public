"""Strategy class resolver — handles _paper_twin suffix."""

import pytest

from tradingtool.strategies import (
    UnknownStrategyError,
    resolve_strategy_class,
)


def test_resolve_real_strategy_name() -> None:
    """An exact match returns the registered class."""
    cls = resolve_strategy_class("dual_momentum_weekly")
    assert cls.name == "dual_momentum_weekly"


def test_resolve_paper_twin_returns_base_class() -> None:
    """A twin row's name strips the _paper_twin suffix → real class."""
    cls = resolve_strategy_class("dual_momentum_weekly_paper_twin")
    # Returns the BASE class, so cls.name is still "dual_momentum_weekly".
    assert cls.name == "dual_momentum_weekly"


def test_resolve_unknown_raises() -> None:
    with pytest.raises(UnknownStrategyError):
        resolve_strategy_class("nonexistent_strategy")


def test_resolve_unknown_twin_raises() -> None:
    """Twin suffix that doesn't map to a real class still fails."""
    with pytest.raises(UnknownStrategyError):
        resolve_strategy_class("nonexistent_strategy_paper_twin")
