"""FastAPI application entry point."""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.api.health import router as health_router
from app.common.request_id import RequestIdMiddleware
from app.config import Settings, get_settings
from app.db.engine import create_db_engine
from app.db.migrate import upgrade_to_head
from app.logging_setup import configure_logging

APP_NAME = "Medistore"
APP_VERSION = "0.1.0"
logger = logging.getLogger("medistore")


def create_app(settings: Settings | None = None) -> FastAPI:
    """Build the FastAPI app. Startup runs migrations and opens the database."""
    resolved = settings or get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        configure_logging(resolved)
        logger.info("Backend starting, version %s", resolved.app_version)
        upgrade_to_head(resolved)
        engine = create_db_engine(resolved)
        app.state.settings = resolved
        app.state.engine = engine
        logger.info("Backend ready")
        try:
            yield
        finally:
            engine.dispose()
            logger.info("Backend stopped")

    app = FastAPI(
        title=f"{resolved.app_name} API",
        version=resolved.app_version,
        lifespan=lifespan,
    )
    app.add_middleware(RequestIdMiddleware)
    app.include_router(health_router)
    return app


app = create_app()
