from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.config import Settings
from app.db.engine import create_db_engine
from app.db.migrate import upgrade_to_head
from app.domain.permissions import seed_default_roles
from app.main import create_app


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    """Settings that point at a temporary data folder."""
    return Settings(data_dir=tmp_path / "data", jobs_enabled=False)


@pytest.fixture
def db_session(settings: Settings) -> Iterator[Session]:
    """Session on a migrated, seeded temporary database."""
    upgrade_to_head(settings)
    engine = create_db_engine(settings)
    try:
        with Session(engine) as session:
            seed_default_roles(session)
            yield session
    finally:
        engine.dispose()


@pytest.fixture
def client(settings: Settings) -> Iterator[TestClient]:
    """Test client for a fresh app with a temporary database."""
    app = create_app(settings)
    with TestClient(app) as test_client:
        yield test_client
