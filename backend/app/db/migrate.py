"""Run Alembic migrations against the encrypted database."""

from __future__ import annotations

import logging
from pathlib import Path

from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory

from app.config import Settings
from app.db.keys import load_or_create_key
from app.db.snapshot import SnapshotError, read_schema_revision, snapshot_database

BACKEND_DIR = Path(__file__).resolve().parents[2]
ALEMBIC_INI = BACKEND_DIR / "alembic.ini"
logger = logging.getLogger("medistore")


def _snapshot_before_upgrade(config: Config, settings: Settings) -> Path | None:
    """Keep a copy of the database before an upgrade changes its schema."""
    path = settings.database_path
    if not path.exists():
        return None
    try:
        head = ScriptDirectory.from_config(config).get_current_head()
        key = load_or_create_key(settings.data_dir, settings.key_filename)
        current = read_schema_revision(path, key=key)
    except (SnapshotError, ValueError, OSError):
        return None
    if current == head:
        return None
    folder = settings.data_dir / "backups"
    folder.mkdir(parents=True, exist_ok=True)
    destination = folder / f"pre-upgrade-{current or 'empty'}.mdb"
    counter = 1
    while destination.exists():
        destination = folder / f"pre-upgrade-{current or 'empty'}-{counter}.mdb"
        counter += 1
    snapshot_database(path, destination, source_key=key, dest_key=key)
    logger.info("Saved pre-upgrade database copy: %s", destination.name)
    return destination


def upgrade_to_head(settings: Settings) -> None:
    """Apply all pending migrations. Safe to call on every start."""
    config = Config(str(ALEMBIC_INI))
    config.attributes["settings"] = settings
    _snapshot_before_upgrade(config, settings)
    command.upgrade(config, "head")
