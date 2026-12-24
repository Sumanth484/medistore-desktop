"""Licensing service settings loaded from LICENSING_ environment variables."""

from __future__ import annotations

from pathlib import Path

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

SERVER_DIR = Path(__file__).resolve().parents[1]


def default_dashboard_dist_dir() -> Path:
    return SERVER_DIR.parent / "dashboard" / "dist"


class Settings(BaseSettings):
    """Central licensing settings. Environment variables use the LICENSING_ prefix."""

    model_config = SettingsConfigDict(
        env_prefix="LICENSING_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    database_url: str = "postgresql+psycopg://medistore:medistore@127.0.0.1:5432/medistore_licensing"
    signing_key_file: Path | None = None
    signing_key_hex: str | None = None
    signing_kid: str = "prod-1"
    admin_session_hours: int = 12
    max_failed_login_attempts: int = 5
    account_lock_minutes: int = 15
    login_rate_limit_per_minute: int = 10
    allowed_origins: str = "http://127.0.0.1:5174,http://localhost:5174"
    dashboard_dist_dir: Path = Field(default_factory=default_dashboard_dist_dir)
    request_timeout_seconds: int = 300
    admin_username: str | None = None
    admin_password: str | None = None

    @field_validator("signing_key_file", mode="before")
    @classmethod
    def _empty_path_to_none(cls, value: object) -> object:
        if value == "":
            return None
        return value

    @property
    def origin_list(self) -> list[str]:
        return [item.strip() for item in self.allowed_origins.split(",") if item.strip()]


def get_settings() -> Settings:
    return Settings()
