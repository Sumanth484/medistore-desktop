"""Application settings loaded from environment variables and an optional .env file."""

from __future__ import annotations

import os
import sys
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


def default_data_dir() -> Path:
    """Return the per-machine data folder: ProgramData on Windows, home elsewhere."""
    if sys.platform == "win32":
        program_data = os.environ.get("PROGRAMDATA")
        if program_data:
            return Path(program_data) / "Medistore"
    return Path.home() / ".local" / "share" / "medistore"


def default_frontend_dist_dir() -> Path:
    """Return the Vite production build directory in the repository layout."""
    return Path(__file__).resolve().parents[2] / "frontend" / "dist"


class Settings(BaseSettings):
    """Backend settings. Environment variables use the MEDISTORE_ prefix."""

    model_config = SettingsConfigDict(
        env_prefix="MEDISTORE_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "Medistore"
    app_version: str = "0.1.0"
    host: str = "127.0.0.1"
    port: int = 8000
    data_dir: Path = Field(default_factory=default_data_dir)
    frontend_dist_dir: Path = Field(default_factory=default_frontend_dist_dir)
    db_filename: str = "medistore.db"
    key_filename: str = "db.key"
    busy_timeout_ms: int = 5000
    log_level: str = "INFO"
    log_max_bytes: int = 1_000_000
    log_backup_count: int = 5
    session_idle_minutes: int = 5
    session_hours: int = 12
    max_failed_login_attempts: int = 5
    account_lock_minutes: int = 15

    @property
    def database_path(self) -> Path:
        """Full path of the encrypted SQLite database file."""
        return self.data_dir / self.db_filename

    @property
    def key_path(self) -> Path:
        """Full path of the database key file."""
        return self.data_dir / self.key_filename


def get_settings() -> Settings:
    """Read settings from the current environment."""
    return Settings()
