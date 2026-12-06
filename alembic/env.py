"""Alembic environment script.

Imports the SQLAlchemy MetaData from tradingtool.models.base so that
autogenerate works. The DB URL is pulled from get_settings() (env-driven),
not from alembic.ini.
"""

import asyncio
from logging.config import fileConfig

from sqlalchemy import pool
from sqlalchemy.engine import Connection
from sqlalchemy.ext.asyncio import async_engine_from_config

from alembic import context
from tradingtool.models import (
    Base,  # imported to populate Base.metadata; concrete models added in Task 7a
)
from tradingtool.settings import get_settings

config = context.config
if config.config_file_name is not None:
    # disable_existing_loggers=False: don't silence app loggers that are
    # already configured (e.g. tradingtool.*). The Python logging default is
    # True, which would disable every logger not listed in alembic.ini and
    # break test assertions that capture log output.
    fileConfig(config.config_file_name, disable_existing_loggers=False)

target_metadata = Base.metadata


def run_migrations_offline() -> None:
    context.configure(
        url=get_settings().database_url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()


def do_run_migrations(connection: Connection) -> None:
    context.configure(connection=connection, target_metadata=target_metadata)
    with context.begin_transaction():
        context.run_migrations()


async def run_migrations_online() -> None:
    cfg = config.get_section(config.config_ini_section) or {}
    cfg["sqlalchemy.url"] = get_settings().database_url

    connectable = async_engine_from_config(
        cfg,
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )
    async with connectable.connect() as connection:
        await connection.run_sync(do_run_migrations)
    await connectable.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    asyncio.run(run_migrations_online())
