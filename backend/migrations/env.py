"""Alembic migration environment.

Forward-only numbered scripts. Migrations run against the encrypted SQLCipher
database built from the app settings. A Settings object can be injected with
``config.attributes["settings"]``; otherwise the environment is read.
"""

from __future__ import annotations

from logging.config import fileConfig

from alembic import context

from app.config import Settings, get_settings
from app.db import models  # noqa: F401
from app.db.base import Base
from app.db.engine import create_db_engine

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name, disable_existing_loggers=False)

target_metadata = Base.metadata


def _settings() -> Settings:
    injected = config.attributes.get("settings")
    if isinstance(injected, Settings):
        return injected
    return get_settings()


def run_migrations_offline() -> None:
    """Offline mode is not supported: migrations need the database key."""
    raise RuntimeError("Offline migrations are not supported. Run Alembic online.")


def run_migrations_online() -> None:
    """Run migrations on the encrypted SQLCipher database."""
    engine = create_db_engine(_settings())
    try:
        with engine.connect() as connection:
            context.configure(
                connection=connection,
                target_metadata=target_metadata,
                render_as_batch=True,
            )
            with context.begin_transaction():
                context.run_migrations()
    finally:
        engine.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
