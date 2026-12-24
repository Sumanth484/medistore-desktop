import base64
import sqlite3

import pytest

from app.config import Settings
from app.db.engine import create_db_engine
from app.db.keys import FILE_HEADER, KEY_BYTES, load_or_create_key
from app.db.migrate import upgrade_to_head


def test_key_created_once_and_reused(settings: Settings) -> None:
    key = load_or_create_key(settings.data_dir, settings.key_filename)
    assert len(key) == KEY_BYTES
    assert settings.key_path.exists()
    assert load_or_create_key(settings.data_dir, settings.key_filename) == key


def test_key_file_is_wrapped_with_dpapi(settings: Settings) -> None:
    key = load_or_create_key(settings.data_dir, settings.key_filename)
    text = settings.key_path.read_text(encoding="ascii")
    lines = text.splitlines()
    assert lines[0] == FILE_HEADER
    assert key.hex() not in text
    blob = base64.b64decode(lines[1], validate=True)
    assert key not in blob
    assert len(blob) > KEY_BYTES
    assert load_or_create_key(settings.data_dir, settings.key_filename) == key


def test_plain_hex_key_file_is_rejected(settings: Settings) -> None:
    settings.data_dir.mkdir(parents=True, exist_ok=True)
    settings.key_path.write_text("ab" * KEY_BYTES, encoding="ascii")
    with pytest.raises(ValueError, match="not a DPAPI key file"):
        load_or_create_key(settings.data_dir, settings.key_filename)


def test_tampered_key_file_is_rejected(settings: Settings) -> None:
    key = load_or_create_key(settings.data_dir, settings.key_filename)
    lines = settings.key_path.read_text(encoding="ascii").splitlines()
    blob = bytearray(base64.b64decode(lines[1]))
    blob[len(blob) // 2] ^= 0xFF
    tampered = base64.b64encode(bytes(blob)).decode("ascii")
    settings.key_path.write_text(f"{FILE_HEADER}\n{tampered}\n", encoding="ascii")
    with pytest.raises(ValueError, match="cannot be decrypted"):
        load_or_create_key(settings.data_dir, settings.key_filename)
    assert len(key) == KEY_BYTES


def test_pragmas_and_cipher_are_enabled(settings: Settings) -> None:
    engine = create_db_engine(settings)
    try:
        with engine.connect() as connection:
            assert connection.exec_driver_sql("PRAGMA cipher_version").scalar() is not None
            assert connection.exec_driver_sql("PRAGMA journal_mode").scalar() == "wal"
            assert connection.exec_driver_sql("PRAGMA foreign_keys").scalar() == 1
            assert connection.exec_driver_sql("PRAGMA synchronous").scalar() == 2
    finally:
        engine.dispose()


def test_database_file_is_encrypted(settings: Settings) -> None:
    upgrade_to_head(settings)
    raw = settings.database_path.read_bytes()
    assert raw[:16] != b"SQLite format 3\x00"
    plain = sqlite3.connect(settings.database_path)
    try:
        with pytest.raises(sqlite3.DatabaseError):
            plain.execute("SELECT name FROM sqlite_master").fetchall()
    finally:
        plain.close()


def test_migration_creates_app_meta_and_records_revision(settings: Settings) -> None:
    upgrade_to_head(settings)
    upgrade_to_head(settings)
    engine = create_db_engine(settings)
    try:
        with engine.connect() as connection:
            revision = connection.exec_driver_sql(
                "SELECT version_num FROM alembic_version"
            ).scalar()
            tables = set(
                connection.exec_driver_sql(
                    "SELECT name FROM sqlite_master WHERE type = 'table'"
                ).scalars()
            )
    finally:
        engine.dispose()
    assert revision == "0014_subscription_licensing"
    assert {"app_meta", "alembic_version"} <= tables
