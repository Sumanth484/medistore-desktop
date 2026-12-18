from fastapi import FastAPI

from app.main import APP_NAME, create_app


def test_create_app_returns_fastapi_instance() -> None:
    app = create_app()
    assert isinstance(app, FastAPI)
    assert app.title == f"{APP_NAME} API"
