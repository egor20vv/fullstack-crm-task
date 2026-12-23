"""Run migrations using the same database configuration as the API."""

import asyncio
import logging
from logging.config import fileConfig

from alembic import context
from sqlalchemy import Connection
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool

from app.settings import AppSettings
from common.database.metadata import metadata
from modules.crm.infrastructure import tables as crm_tables  # noqa: F401
from modules.runs.infrastructure import tables as run_tables  # noqa: F401


config = context.config
if config.config_file_name is not None:
    fileConfig(config.config_file_name)
logging.getLogger("alembic").setLevel(AppSettings().log_level.upper())


def run_migrations(connection: Connection) -> None:
    """Apply revisions on an existing connection."""
    context.configure(connection=connection, target_metadata=metadata)
    with context.begin_transaction():
        context.run_migrations()


async def run_online() -> None:
    """Open an async connection and run the synchronous migration API."""
    engine = create_async_engine(AppSettings().database_url, poolclass=NullPool)
    try:
        async with engine.connect() as connection:
            await connection.run_sync(run_migrations)
    finally:
        await engine.dispose()


if context.is_offline_mode():
    context.configure(
        url=AppSettings().database_url,
        target_metadata=metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()
else:
    asyncio.run(run_online())
