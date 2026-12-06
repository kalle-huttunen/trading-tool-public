"""Strategy registry + auto-discovery.

Walks the `tradingtool.strategies` package on first import; every module
whose name does not start with `_` is imported. Strategies use the
@register_strategy decorator at module top-level to add themselves to
the registry.

Public surface:
  - register_strategy: decorator. Apply to a BaseStrategy subclass.
  - get_strategy(name): look up by name. Raises UnknownStrategyError.
  - list_strategies(): all registered classes (not instances).
  - DuplicateStrategyError / UnknownStrategyError: stable exception types.

Test isolation:
  - _clear_registry_for_test() wipes the in-memory registry; tests that
    construct their own strategies use it to avoid leaking state.
  - _discover_strategies() can be called to re-trigger the walk after a
    clear (e.g., for the auto-discovery integration test).
"""

from __future__ import annotations

import importlib
import pkgutil
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from tradingtool.strategies.base import BaseStrategy


class DuplicateStrategyError(Exception):
    """Two classes registered with the same `name`. Configuration bug."""


class UnknownStrategyError(KeyError):
    """get_strategy(name) called with a name that was never registered."""


_REGISTRY: dict[str, type[BaseStrategy]] = {}


def register_strategy(cls: type[BaseStrategy]) -> type[BaseStrategy]:
    """Decorator: record `cls` in the registry keyed by `cls.name`."""
    if not hasattr(cls, "name") or not isinstance(cls.name, str) or not cls.name:
        raise AttributeError(
            f"{cls.__qualname__}: missing or empty `name` ClassVar; "
            "every strategy must declare a unique snake_case name."
        )
    if cls.name in _REGISTRY:
        raise DuplicateStrategyError(
            f"Strategy name {cls.name!r} is already registered "
            f"(by {_REGISTRY[cls.name].__qualname__}); "
            f"{cls.__qualname__} would clash."
        )
    _REGISTRY[cls.name] = cls
    return cls


def get_strategy(name: str) -> type[BaseStrategy]:
    """Look up a registered strategy class by name."""
    try:
        return _REGISTRY[name]
    except KeyError as exc:
        raise UnknownStrategyError(
            f"No strategy registered with name {name!r}. Known: {sorted(_REGISTRY)}"
        ) from exc


def list_strategies() -> list[type[BaseStrategy]]:
    """All registered strategy classes (deterministic order by name)."""
    return [_REGISTRY[name] for name in sorted(_REGISTRY)]


_PAPER_TWIN_SUFFIX = "_paper_twin"


def resolve_strategy_class(name: str) -> type[BaseStrategy]:
    """Look up the class for `name`, stripping a `_paper_twin` suffix first.

    Paper-twin rows in the `strategies` table share their parent's class
    (so generate_signals is byte-identical). This resolver is the single
    place that knows about the suffix convention; everything else calls
    `get_strategy` directly.
    """
    if name.endswith(_PAPER_TWIN_SUFFIX):
        base_name = name[: -len(_PAPER_TWIN_SUFFIX)]
        return get_strategy(base_name)
    return get_strategy(name)


def _clear_registry_for_test() -> None:
    """Test-only: wipe the registry. Production code should never call this."""
    _REGISTRY.clear()


def _discover_strategies() -> None:
    """Import every non-underscored module under `tradingtool.strategies`.

    Importing a strategy module triggers its `@register_strategy` decorator
    at module top level, which adds the class to `_REGISTRY`. Re-callable
    (idempotent) thanks to Python's module-import cache, but a registry
    clear must be paired with a re-discover if you want the registrations
    back.
    """
    import tradingtool.strategies as pkg

    for module_info in pkgutil.iter_modules(pkg.__path__):
        if module_info.name.startswith("_"):
            continue
        if module_info.name == "base":
            # `base.py` defines the ABC + value objects; importing it has
            # no side effect on the registry, but skipping it is faster.
            continue
        importlib.import_module(f"tradingtool.strategies.{module_info.name}")


# Trigger discovery on first package import. After Task 6 lands
# dual_momentum_weekly, this auto-loads it.
_discover_strategies()
