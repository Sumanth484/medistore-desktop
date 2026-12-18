"""Health endpoint for the desktop shell and install checks."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Request, Response, status
from pydantic import BaseModel
from sqlalchemy import Engine
from sqlalchemy.exc import SQLAlchemyError

from app.config import Settings

router = APIRouter(tags=["health"])


class HealthResponse(BaseModel):
    status: str
    app: str
    version: str
    database: str
    schema_revision: str | None


def _check_database(engine: Engine) -> tuple[bool, str | None]:
    """Return (ok, schema revision). ok is false when the database cannot be read."""
    try:
        with engine.connect() as connection:
            cipher_version = connection.exec_driver_sql("PRAGMA cipher_version").scalar()
            revision = connection.exec_driver_sql(
                "SELECT version_num FROM alembic_version"
            ).scalar()
    except SQLAlchemyError:
        return False, None
    if not cipher_version:
        return False, None
    return True, str(revision) if revision is not None else None


@router.get("/health", response_model=HealthResponse)
def health(request: Request, response: Response) -> HealthResponse:
    """Report whether the backend and its encrypted database are ready."""
    state: Any = request.app.state
    settings: Settings = state.settings
    engine: Engine = state.engine
    ok, revision = _check_database(engine)
    if not ok:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return HealthResponse(
        status="ok" if ok else "error",
        app=settings.app_name,
        version=settings.app_version,
        database="ok" if ok else "error",
        schema_revision=revision,
    )
