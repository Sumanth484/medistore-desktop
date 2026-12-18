from pathlib import Path

import pytest

from app.config import Settings


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    """Settings that point at a temporary data folder."""
    return Settings(data_dir=tmp_path / "data")
