"""Alembic migration environment.

Two things worth noting for whoever touches this next:

1. The database URL comes from `get_settings()` — the same Settings class
   main.py uses — never a hardcoded string or a separately-maintained
   alembic.ini value. One source of truth for "what database are we
   talking to."
2. This project's engine is async (asyncpg), so migrations run through
   `async_engine_from_config` + `run_sync`, not the sync template Alembic
   generates by default.

`target_metadata` currently points at an empty `Base` (no models exist
yet — this is the repository/backend-foundation milestone). Once ORM
models are added, import them here (or from a package `__init__` that
imports all of them) so Alembic's autogenerate can see them.
"""

import asyncio
from logging.config import fileConfig

from sqlalchemy import pool
from sqlalchemy.ext.asyncio import AsyncEngine, async_engine_from_config

from alembic import context
from opspilot.core.config import get_settings
from opspilot.db.base import Base

# TODO(next milestone): import ORM models here once they exist, e.g.
#   from opspilot.domain.models import incident, user  # noqa: F401
# so Base.metadata is populated for autogenerate.

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata

config.set_main_option("sqlalchemy.url", get_settings().database_url)


def run_migrations_offline() -> None:
    """Generate SQL without a live DB connection (`alembic upgrade --sql`)."""
    url = config.get_main_option("sqlalchemy.url")
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()


def _run_migrations_sync(connection: object) -> None:
    context.configure(connection=connection, target_metadata=target_metadata)  # type: ignore[arg-type]
    with context.begin_transaction():
        context.run_migrations()


async def run_migrations_online() -> None:
    """Run migrations against a live (async) database connection."""
    connectable: AsyncEngine = async_engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )

    async with connectable.connect() as connection:
        await connection.run_sync(_run_migrations_sync)

    await connectable.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    asyncio.run(run_migrations_online())
