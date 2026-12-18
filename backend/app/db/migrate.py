"""Run Alembic migrations against the encrypted database."""

from __future__ import annotations

from pathlib import Path

from alembic import command
from alembic.config import Config

from app.config import Settings

BACKEND_DIR = Path(__file__).resolve().parents[2]
ALEMBIC_INI = BACKEND_DIR / "alembic.ini"


def upgrade_to_head(settings: Settings) -> None:
    """Apply all pending migrations. Safe to call on every start."""
    config = Config(str(ALEMBIC_INI))
    config.attributes["settings"] = settings
    command.upgrade(config, "head")
