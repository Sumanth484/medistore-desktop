from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app


def test_health_reports_ok(settings: Settings) -> None:
    app = create_app(settings)
    with TestClient(app) as client:
        response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "app": "Medistore",
        "version": "0.1.0",
        "database": "ok",
        "schema_revision": "0014_subscription_licensing",
    }
    assert settings.database_path.exists()
    assert settings.key_path.exists()


def test_health_returns_503_when_schema_is_missing(settings: Settings) -> None:
    app = create_app(settings)
    with TestClient(app) as client:
        with app.state.engine.begin() as connection:
            connection.exec_driver_sql("DROP TABLE alembic_version")
        response = client.get("/health")
    assert response.status_code == 503
    body = response.json()
    assert body["status"] == "error"
    assert body["database"] == "error"
    assert body["schema_revision"] is None
