from decimal import Decimal

import pytest

from tradingtool.settings import Settings


def test_settings_loads_from_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("POSTGRES_USER", "test_user")
    monkeypatch.setenv("POSTGRES_PASSWORD", "test_pw")
    monkeypatch.setenv("POSTGRES_HOST", "db.example.com")
    monkeypatch.setenv("POSTGRES_PORT", "5433")
    monkeypatch.setenv("POSTGRES_DB", "test_db")
    monkeypatch.setenv("LIVE_TRADING_ENABLED", "true")
    monkeypatch.setenv("SYSTEM_MAX_LIVE_STRATEGIES", "5")
    monkeypatch.setenv("SYSTEM_MAX_LIVE_DRAWDOWN", "0.15")

    s = Settings()

    assert s.postgres_user == "test_user"
    assert s.postgres_port == 5433
    assert s.live_trading_enabled is True
    assert s.system_max_live_strategies == 5
    assert s.system_max_live_drawdown == Decimal("0.15")


def test_live_trading_defaults_off(monkeypatch: pytest.MonkeyPatch) -> None:
    """Safety default: real-money trading must require an explicit flip."""
    for var in ["LIVE_TRADING_ENABLED"]:
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setenv("POSTGRES_USER", "u")
    monkeypatch.setenv("POSTGRES_PASSWORD", "p")
    monkeypatch.setenv("POSTGRES_DB", "d")

    s = Settings()

    assert s.live_trading_enabled is False


def test_database_url_formats_correctly(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("POSTGRES_USER", "u")
    monkeypatch.setenv("POSTGRES_PASSWORD", "p")
    monkeypatch.setenv("POSTGRES_HOST", "h")
    monkeypatch.setenv("POSTGRES_PORT", "5432")
    monkeypatch.setenv("POSTGRES_DB", "d")

    s = Settings()

    assert s.database_url == "postgresql+asyncpg://u:p@h:5432/d"


def test_get_settings_returns_singleton(monkeypatch: pytest.MonkeyPatch) -> None:
    """get_settings() should return the same instance on repeated calls."""
    monkeypatch.setenv("POSTGRES_USER", "u")
    monkeypatch.setenv("POSTGRES_PASSWORD", "p")
    monkeypatch.setenv("POSTGRES_DB", "d")

    import tradingtool.settings as m

    m._settings = None  # reset cache for this test
    a = m.get_settings()
    b = m.get_settings()
    assert a is b


def test_settings_loads_alpaca_http_defaults(monkeypatch: pytest.MonkeyPatch) -> None:
    """HTTP plumbing knobs have sensible defaults so a fresh .env still works."""
    for var in (
        "ALPACA_REQUEST_TIMEOUT_SECONDS",
        "ALPACA_MAX_CONCURRENT_REQUESTS",
        "ALPACA_MAX_RETRIES",
        "ALPACA_RETRY_MIN_WAIT_SECONDS",
        "ALPACA_RETRY_MAX_WAIT_SECONDS",
    ):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setenv("POSTGRES_USER", "u")
    monkeypatch.setenv("POSTGRES_PASSWORD", "p")
    monkeypatch.setenv("POSTGRES_DB", "d")

    s = Settings(_env_file=None)  # type: ignore[call-arg]

    assert s.alpaca_request_timeout_seconds == 10.0
    assert s.alpaca_max_concurrent_requests == 4
    assert s.alpaca_max_retries == 3
    assert s.alpaca_retry_min_wait_seconds == 1.0
    assert s.alpaca_retry_max_wait_seconds == 10.0


def test_settings_alpaca_http_overrides_from_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """Operator can tune retry behaviour via env without code changes."""
    monkeypatch.setenv("POSTGRES_USER", "u")
    monkeypatch.setenv("POSTGRES_PASSWORD", "p")
    monkeypatch.setenv("POSTGRES_DB", "d")
    monkeypatch.setenv("ALPACA_REQUEST_TIMEOUT_SECONDS", "30")
    monkeypatch.setenv("ALPACA_MAX_CONCURRENT_REQUESTS", "8")
    monkeypatch.setenv("ALPACA_MAX_RETRIES", "5")

    s = Settings()

    assert s.alpaca_request_timeout_seconds == 30.0
    assert s.alpaca_max_concurrent_requests == 8
    assert s.alpaca_max_retries == 5


def test_postgres_port_default_is_the_published_host_port(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """With no POSTGRES_PORT set, a host process must reach the port
    docker-compose publishes by default (5433, see docs/configuration.md)."""
    monkeypatch.delenv("POSTGRES_PORT", raising=False)
    monkeypatch.setenv("POSTGRES_USER", "u")
    monkeypatch.setenv("POSTGRES_PASSWORD", "p")
    monkeypatch.setenv("POSTGRES_DB", "d")

    s = Settings(_env_file=None)  # type: ignore[call-arg]

    assert s.postgres_port == 5433
