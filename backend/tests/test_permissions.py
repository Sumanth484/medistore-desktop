import subprocess
import sys
from pathlib import Path

import pytest

from app.config import Settings
from app.db.engine import create_db_engine
from app.db.keys import load_or_create_key
from app.db.permissions import (
    ADMINISTRATORS_SID,
    current_user_sid,
    restrict_to_current_user,
)

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="Windows permissions only")


def _access_sids(path: Path) -> set[str]:
    """Return the account SIDs that have access to path, using PowerShell."""
    escaped = str(path).replace("'", "''")
    script = (
        f"$acl = Get-Acl -LiteralPath '{escaped}'; "
        "$acl.Access | ForEach-Object { "
        "$_.IdentityReference.Translate("
        "[System.Security.Principal.SecurityIdentifier]).Value }"
    )
    result = subprocess.run(
        ["powershell.exe", "-NoProfile", "-Command", script],
        capture_output=True,
        text=True,
        check=True,
    )
    return set(result.stdout.split())


def _allowed_sids() -> set[str]:
    return {current_user_sid(), ADMINISTRATORS_SID}


def test_data_folder_and_key_file_allow_only_user_and_administrators(
    settings: Settings,
) -> None:
    load_or_create_key(settings.data_dir, settings.key_filename)
    assert _access_sids(settings.data_dir) == _allowed_sids()
    assert _access_sids(settings.key_path) == _allowed_sids()


def test_existing_files_are_restricted(settings: Settings) -> None:
    nested = settings.data_dir / "backups"
    nested.mkdir(parents=True)
    old_file = nested / "old.txt"
    old_file.write_text("data", encoding="utf-8")
    restrict_to_current_user(settings.data_dir)
    assert _access_sids(settings.data_dir) == _allowed_sids()
    assert _access_sids(nested) == _allowed_sids()
    assert _access_sids(old_file) == _allowed_sids()


def test_new_files_inherit_restrictions(settings: Settings) -> None:
    restrict_to_current_user(settings.data_dir)
    new_file = settings.data_dir / "logs" / "later.log"
    new_file.parent.mkdir()
    new_file.write_text("entry", encoding="utf-8")
    assert _access_sids(new_file.parent) == _allowed_sids()
    assert _access_sids(new_file) == _allowed_sids()


def test_database_file_is_restricted(settings: Settings) -> None:
    engine = create_db_engine(settings)
    try:
        with engine.connect() as connection:
            connection.exec_driver_sql("SELECT 1")
    finally:
        engine.dispose()
    assert _access_sids(settings.database_path) == _allowed_sids()
    assert _access_sids(settings.key_path) == _allowed_sids()
