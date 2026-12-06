import pytest
from sqlalchemy import inspect, text
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession

pytestmark = pytest.mark.asyncio(loop_scope="session")

EXPECTED_TABLES = {
    "markets",
    "strategies",
    "strategy_promotion_log",
    "signals",
    "orders",
    "fills",
    "positions",
    "daily_snapshots",
    "market_data_daily",
    "fx_rates_daily",
    "backtest_runs",
    "system_settings",
    "system_settings_history",
    "market_universe",
    "market_universe_history",
    "news_events",
    "ticker_quarantines",
    "alembic_version",
}


@pytest.mark.integration
@pytest.mark.asyncio
async def test_all_tables_created(engine: AsyncEngine) -> None:
    async with engine.connect() as conn:
        tables = await conn.run_sync(lambda c: set(inspect(c).get_table_names()))
    missing = EXPECTED_TABLES - tables
    extra = tables - EXPECTED_TABLES
    assert not missing, f"Missing tables: {missing}"
    assert not extra, f"Unexpected tables: {extra}"


@pytest.mark.integration
@pytest.mark.asyncio
async def test_strategies_has_cash_balance_column(db_session: AsyncSession) -> None:
    """Migration 0005 adds cash_balance to strategies."""
    result = await db_session.execute(
        text(
            "SELECT column_name, data_type, is_nullable, column_default "
            "FROM information_schema.columns "
            "WHERE table_name='strategies' AND column_name='cash_balance'"
        )
    )
    row = result.first()
    assert row is not None, "cash_balance column missing from strategies"
    assert row.data_type == "numeric"
    assert row.is_nullable == "NO"
    assert row.column_default is not None
    assert "0" in row.column_default


@pytest.mark.integration
@pytest.mark.asyncio
async def test_strategies_has_cash_anchor_at_column(db_session: AsyncSession) -> None:
    """Migration 0005 also adds nullable cash_anchor_at (timestamptz)."""
    result = await db_session.execute(
        text(
            "SELECT column_name, data_type, is_nullable, column_default "
            "FROM information_schema.columns "
            "WHERE table_name='strategies' AND column_name='cash_anchor_at'"
        )
    )
    row = result.first()
    assert row is not None, "cash_anchor_at column missing from strategies"
    assert row.data_type == "timestamp with time zone"
    assert row.is_nullable == "YES", "cash_anchor_at must be nullable (NULL = never initialized)"
    assert row.column_default is None


@pytest.mark.integration
@pytest.mark.asyncio
async def test_strategies_mode_check_constraint(engine: AsyncEngine) -> None:
    """Schema should reject mode values outside {paper, live}."""
    async with engine.connect() as conn:
        with pytest.raises(Exception, match="ck_strategies_mode"):
            await conn.execute(
                text(
                    "INSERT INTO strategies (name, markets, mode, status, "
                    "capital_allocated, capital_currency) "
                    "VALUES ('test_bad_mode', ARRAY['US'], 'halted', 'enabled', 0, 'EUR')"
                )
            )
