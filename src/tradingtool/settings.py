"""Application settings loaded from environment variables / .env file.

Safety defaults live here: LIVE_TRADING_ENABLED defaults to False so that
real-money trading requires an explicit operator action (env flip + restart).
See the design spec (not published) Section 15.

Design note: Settings are exposed via get_settings() rather than a module-level
singleton. This avoids import-time evaluation of required env vars, making the
module safely importable in tests where monkeypatch.setenv runs *after* import.
Callers: use `get_settings()` everywhere, never `from tradingtool.settings import settings`.
"""

from decimal import Decimal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # Postgres
    postgres_user: str
    postgres_password: str
    postgres_host: str = "localhost"
    postgres_port: int = 5433
    postgres_db: str
    postgres_test_db: str = "tradingtool_test"

    # App
    app_host: str = "0.0.0.0"
    app_port: int = 8000
    log_level: str = "INFO"
    frontend_origin: str = "http://localhost:5193"
    enable_scheduler_lifespan: bool = False

    # Safety defaults
    live_trading_enabled: bool = False
    system_max_live_strategies: int = 3
    system_max_live_drawdown: Decimal = Field(default=Decimal("0.10"))

    # Reporting
    reporting_currency: str = "EUR"

    # Alpaca (credentials + base URLs)
    alpaca_api_key: str = ""
    alpaca_api_secret: str = ""
    alpaca_base_url_paper: str = "https://paper-api.alpaca.markets"
    alpaca_base_url_live: str = "https://api.alpaca.markets"
    alpaca_data_base_url: str = "https://data.alpaca.markets"

    # E2E / CI seam: set true only in Playwright webServer to skip the live
    # Alpaca broker probe on universe add. Never set in production.
    skip_broker_probe: bool = False

    # Alpaca HTTP plumbing — defaults tuned for Alpaca's documented limits
    # (200 req/min on trading API; lower on data). Bump retries before bumping
    # concurrency: 429s should back off, not pile on.
    alpaca_request_timeout_seconds: float = 10.0
    alpaca_max_concurrent_requests: int = 4
    alpaca_max_retries: int = 3
    alpaca_retry_min_wait_seconds: float = 1.0
    alpaca_retry_max_wait_seconds: float = 10.0

    @property
    def database_url(self) -> str:
        return (
            f"postgresql+asyncpg://{self.postgres_user}:{self.postgres_password}"
            f"@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"
        )

    @property
    def test_database_url(self) -> str:
        return (
            f"postgresql+asyncpg://{self.postgres_user}:{self.postgres_password}"
            f"@{self.postgres_host}:{self.postgres_port}/{self.postgres_test_db}"
        )


_settings: Settings | None = None


def get_settings() -> Settings:
    """Return the cached Settings instance (lazy, constructed on first call).

    Use this function instead of importing a module-level `settings` object.
    Tests can safely import this module and then use monkeypatch.setenv before
    calling Settings() directly in their test body.
    """
    global _settings
    if _settings is None:
        _settings = Settings()
    return _settings
