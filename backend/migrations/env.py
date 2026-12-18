"""Alembic migration environment.

Forward-only numbered scripts. The database URL is set by the app settings
once the database layer exists. Until then, ALEMBIC_DATABASE_URL may be used
for local experiments.
"""

import os
from logging.config import fileConfig

from alembic import context
from sqlalchemy import engine_from_config, pool

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

# Set to Base.metadata once models are added to app/db/.
target_metadata = None


def _database_url() -> str:
    url = os.environ.get("ALEMBIC_DATABASE_URL", "")
    if not url:
        raise RuntimeError(
            "Database URL is not configured. Set ALEMBIC_DATABASE_URL or "
            "connect Alembic to app settings."
        )
    return url


def run_migrations_offline() -> None:
    """Run migrations without a database connection (SQL output only)."""
    context.configure(
        url=_database_url(),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        render_as_batch=True,
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """Run migrations against a live database connection."""
    section = config.get_section(config.config_ini_section, {})
    section["sqlalchemy.url"] = _database_url()
    connectable = engine_from_config(
        section,
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )
    with connectable.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            render_as_batch=True,
        )
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
