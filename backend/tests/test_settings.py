from pathlib import Path

import pytest

from app.config import get_settings


def test_defaults_bind_localhost_only(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    data_dir = tmp_path / "envdata"
    monkeypatch.setenv("MEDISTORE_DATA_DIR", str(data_dir))
    settings = get_settings()
    assert settings.host == "127.0.0.1"
    assert settings.port == 8000
    assert settings.data_dir == data_dir
    assert settings.database_path == data_dir / "medistore.db"
    assert settings.key_path == data_dir / "db.key"


def test_env_vars_override_defaults(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    data_dir = tmp_path / "envdata"
    monkeypatch.setenv("MEDISTORE_DATA_DIR", str(data_dir))
    monkeypatch.setenv("MEDISTORE_PORT", "8123")
    settings = get_settings()
    assert settings.port == 8123
    assert settings.data_dir == data_dir
