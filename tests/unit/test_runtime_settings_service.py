"""Unit tests for runtime_settings_service pure helpers + readers.

Reader tests use an AsyncMock for the session — they exercise the
env-fallback branch and the row-present branch in isolation. DB-backed
read tests live in tests/integration/test_runtime_settings_service.py.
"""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

import pytest

from tradingtool.services import runtime_settings_service as svc


def test_writable_keys_constant() -> None:
    assert (
        frozenset(
            {
                "live_trading_enabled",
                "live_kill_engaged",
                "system_max_live_strategies",
            }
        )
        == svc.WRITABLE_KEYS
    )


def test_wrap_value_bool_key() -> None:
    assert svc._wrap_value("live_trading_enabled", True) == {"enabled": True}
    assert svc._wrap_value("live_trading_enabled", False) == {"enabled": False}
    assert svc._wrap_value("live_kill_engaged", True) == {"engaged": True}
    assert svc._wrap_value("live_kill_engaged", False) == {"engaged": False}


def test_wrap_value_int_key() -> None:
    assert svc._wrap_value("system_max_live_strategies", 3) == {"max": 3}
    assert svc._wrap_value("system_max_live_strategies", 99) == {"max": 99}


def test_wrap_value_rejects_unknown_key() -> None:
    with pytest.raises(ValueError, match="not_writable"):
        svc._wrap_value("frontend_origin", "x")


def test_validate_value_type_bool_key_rejects_int() -> None:
    with pytest.raises(TypeError, match="requires bool"):
        svc._validate_value_type("live_trading_enabled", 1)
    with pytest.raises(TypeError, match="requires bool"):
        svc._validate_value_type("live_kill_engaged", 1)


def test_validate_value_type_int_key_rejects_bool() -> None:
    # bool is a subclass of int in Python — must be rejected explicitly.
    with pytest.raises(TypeError, match="requires int"):
        svc._validate_value_type("system_max_live_strategies", True)


def test_validate_value_type_int_key_rejects_str() -> None:
    with pytest.raises(TypeError, match="requires int"):
        svc._validate_value_type("system_max_live_strategies", "3")


def test_validate_value_type_int_key_rejects_below_one() -> None:
    with pytest.raises(ValueError, match=">= 1"):
        svc._validate_value_type("system_max_live_strategies", 0)


def test_validate_value_type_rejects_unknown_key() -> None:
    with pytest.raises(ValueError, match="not_writable"):
        svc._validate_value_type("frontend_origin", "x")


@pytest.mark.asyncio
async def test_get_live_trading_enabled_falls_back_to_env(monkeypatch) -> None:
    session = AsyncMock()
    result = MagicMock()
    result.scalar_one_or_none = MagicMock(return_value=None)
    session.execute = AsyncMock(return_value=result)
    monkeypatch.setattr(
        svc,
        "get_settings",
        lambda: MagicMock(live_trading_enabled=True, system_max_live_strategies=7),
    )

    assert await svc.get_live_trading_enabled(session) is True


@pytest.mark.asyncio
async def test_get_live_trading_enabled_uses_row_when_present(monkeypatch) -> None:
    session = AsyncMock()
    row = MagicMock(value={"enabled": True})
    result = MagicMock()
    result.scalar_one_or_none = MagicMock(return_value=row)
    session.execute = AsyncMock(return_value=result)
    # env says False — but row says True
    monkeypatch.setattr(
        svc,
        "get_settings",
        lambda: MagicMock(live_trading_enabled=False, system_max_live_strategies=3),
    )

    assert await svc.get_live_trading_enabled(session) is True


@pytest.mark.asyncio
async def test_get_max_live_strategies_falls_back_to_env(monkeypatch) -> None:
    session = AsyncMock()
    result = MagicMock()
    result.scalar_one_or_none = MagicMock(return_value=None)
    session.execute = AsyncMock(return_value=result)
    monkeypatch.setattr(
        svc,
        "get_settings",
        lambda: MagicMock(live_trading_enabled=False, system_max_live_strategies=5),
    )

    assert await svc.get_max_live_strategies(session) == 5


@pytest.mark.asyncio
async def test_get_max_live_strategies_uses_row_when_present(monkeypatch) -> None:
    session = AsyncMock()
    row = MagicMock(value={"max": 10})
    result = MagicMock()
    result.scalar_one_or_none = MagicMock(return_value=row)
    session.execute = AsyncMock(return_value=result)
    monkeypatch.setattr(
        svc,
        "get_settings",
        lambda: MagicMock(live_trading_enabled=False, system_max_live_strategies=3),
    )

    assert await svc.get_max_live_strategies(session) == 10


@pytest.mark.asyncio
async def test_get_effective_source_non_writable_key_always_env() -> None:
    session = AsyncMock()
    assert await svc.get_effective_source(session, "frontend_origin") == "env"


@pytest.mark.asyncio
async def test_get_effective_source_writable_no_row_returns_env() -> None:
    session = AsyncMock()
    result = MagicMock()
    result.scalar_one_or_none = MagicMock(return_value=None)
    session.execute = AsyncMock(return_value=result)
    assert await svc.get_effective_source(session, "live_trading_enabled") == "env"


@pytest.mark.asyncio
async def test_get_effective_source_writable_with_row_returns_system_settings() -> None:
    session = AsyncMock()
    row = MagicMock(value={"enabled": True})
    result = MagicMock()
    result.scalar_one_or_none = MagicMock(return_value=row)
    session.execute = AsyncMock(return_value=result)
    assert await svc.get_effective_source(session, "live_trading_enabled") == "system_settings"
