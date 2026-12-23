"""Encrypted database snapshots through the SQLCipher online backup API.

A snapshot copies a live encrypted database into another SQLCipher file. The
source and destination can use different keys: the live database uses the key
file, while an owner backup uses a passphrase chosen by the owner.
"""

from __future__ import annotations

import contextlib
from pathlib import Path
from typing import Any

from sqlcipher3 import dbapi2 as sqlcipher_dbapi


class SnapshotError(Exception):
    """A snapshot could not be created or opened."""


def _apply_key(connection: Any, *, key: bytes | None, passphrase: str | None) -> None:
    if key is not None:
        connection.execute(f"PRAGMA key = \"x'{key.hex()}'\"")
        return
    if passphrase is not None:
        escaped = passphrase.replace("'", "''")
        connection.execute(f"PRAGMA key = '{escaped}'")
        return
    raise SnapshotError("A key or passphrase is needed to open a database.")


def open_database(
    path: Path,
    *,
    key: bytes | None = None,
    passphrase: str | None = None,
) -> Any:
    """Open an encrypted SQLCipher database with a raw key or a passphrase."""
    connection = sqlcipher_dbapi.connect(str(path))
    _apply_key(connection, key=key, passphrase=passphrase)
    return connection


def snapshot_database(
    source_path: Path,
    dest_path: Path,
    *,
    source_key: bytes | None = None,
    source_passphrase: str | None = None,
    dest_key: bytes | None = None,
    dest_passphrase: str | None = None,
) -> None:
    """Copy source_path into dest_path with the destination key or passphrase."""
    if dest_path.exists():
        dest_path.unlink()
    dest_path.parent.mkdir(parents=True, exist_ok=True)
    source = open_database(source_path, key=source_key, passphrase=source_passphrase)
    try:
        source.execute("PRAGMA busy_timeout = 5000")
        with contextlib.suppress(Exception):
            source.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        target = open_database(dest_path, key=dest_key, passphrase=dest_passphrase)
        try:
            target.execute("PRAGMA busy_timeout = 5000")
            source.backup(target)
        finally:
            target.close()
    finally:
        source.close()


def read_schema_revision(
    path: Path,
    *,
    key: bytes | None = None,
    passphrase: str | None = None,
) -> str | None:
    """Return the Alembic revision stored in a database, or None when absent."""
    connection = open_database(path, key=key, passphrase=passphrase)
    try:
        cursor = connection.execute("SELECT version_num FROM alembic_version")
        row = cursor.fetchone()
    except Exception as exc:
        raise SnapshotError("Database cannot be opened with this key or passphrase.") from exc
    finally:
        connection.close()
    return str(row[0]) if row is not None else None


def check_integrity(
    path: Path,
    *,
    key: bytes | None = None,
    passphrase: str | None = None,
) -> bool:
    """Run PRAGMA integrity_check on a database and return True when it is 'ok'."""
    connection = open_database(path, key=key, passphrase=passphrase)
    try:
        cursor = connection.execute("PRAGMA integrity_check")
        rows = cursor.fetchall()
    except Exception as exc:
        raise SnapshotError("Database cannot be opened with this key or passphrase.") from exc
    finally:
        connection.close()
    return len(rows) == 1 and str(rows[0][0]).lower() == "ok"
