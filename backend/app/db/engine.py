"""Encrypted SQLCipher database engine for SQLAlchemy."""

from __future__ import annotations

from typing import Any

from sqlalchemy import Engine, create_engine, event
from sqlalchemy.pool import NullPool
from sqlcipher3 import dbapi2 as sqlcipher_dbapi

from app.config import Settings
from app.db.keys import load_or_create_key


def create_db_engine(settings: Settings) -> Engine:
    """Create a SQLAlchemy engine on the encrypted SQLCipher database.

    The key is applied first on every new connection. WAL journal mode, full
    synchronous writes and foreign keys are then enabled, as the blueprint asks.
    """
    database_path = settings.database_path
    database_path.parent.mkdir(parents=True, exist_ok=True)
    key = load_or_create_key(settings.data_dir, settings.key_filename)
    key_hex = key.hex()

    def connect() -> Any:
        connection = sqlcipher_dbapi.connect(str(database_path), check_same_thread=False)
        connection.execute(f"PRAGMA key = \"x'{key_hex}'\"")
        return connection

    engine = create_engine(
        "sqlite+pysqlite://",
        creator=connect,
        module=sqlcipher_dbapi,
        poolclass=NullPool,
    )

    @event.listens_for(engine, "connect")
    def _apply_pragmas(dbapi_connection: Any, _connection_record: Any) -> None:
        cursor = dbapi_connection.cursor()
        try:
            cursor.execute("PRAGMA cipher_memory_security = ON")
            cursor.execute(f"PRAGMA busy_timeout = {int(settings.busy_timeout_ms)}")
            cursor.execute("PRAGMA foreign_keys = ON")
            cursor.execute("PRAGMA journal_mode = WAL")
            cursor.execute("PRAGMA synchronous = FULL")
        finally:
            cursor.close()

    return engine
