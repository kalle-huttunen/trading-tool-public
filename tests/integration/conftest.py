"""Integration test fixtures.

Tests in this tier require a running Postgres on localhost (port from .env)
with a tradingtool_test database. The fixture creates an async engine bound
to the test DB, runs all migrations once per session, and yields per-test
sessions wrapped in a transaction that rolls back on teardown.
"""

import asyncio
from collections.abc import AsyncIterator

import pytest_asyncio
from alembic.config import Config
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from alembic import command
from tradingtool.settings import get_settings


@pytest_asyncio.fixture(scope="session")
async def engine() -> AsyncIterator[AsyncEngine]:
    eng = create_async_engine(get_settings().test_database_url, echo=False, pool_pre_ping=True)
    yield eng
    await eng.dispose()


@pytest_asyncio.fixture(scope="session", autouse=True)
async def _apply_migrations(engine: AsyncEngine) -> None:
    """Apply migrations to the test DB once per session, and redirect the
    cached Settings.postgres_db at the test DB for the rest of the session.

    The redirect is intentional: any production code path that builds a
    fresh DB connection from settings (notably realtime_bus.listen_loop,
    which can't share the SQLAlchemy session) connects to the test DB
    consistently. NOTIFY does not cross database boundaries, so without
    this redirect the listener and the publisher would race on different
    databases and never see each other's events.
    """
    cfg = Config("alembic.ini")
    cfg.set_main_option("script_location", "alembic")
    s = get_settings()
    s.postgres_db = s.postgres_test_db
    await asyncio.get_running_loop().run_in_executor(None, command.upgrade, cfg, "head")


@pytest_asyncio.fixture()
async def db_session(engine: AsyncEngine) -> AsyncIterator[AsyncSession]:
    sm = async_sessionmaker(engine, expire_on_commit=False)
    async with sm() as session:
        yield session
        await session.rollback()
