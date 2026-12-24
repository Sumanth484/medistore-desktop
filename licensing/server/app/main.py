"""FastAPI application for the Medistore central licensing service."""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.api.admin_auth import router as admin_auth_router
from app.api.admin_customers import router as admin_customers_router
from app.api.admin_devices import router as admin_devices_router
from app.api.admin_events import router as admin_events_router
from app.api.admin_licences import router as admin_licences_router
from app.api.devices import router as devices_router
from app.api.errors import register_error_handlers
from app.api.health import router as health_router
from app.common.signing import load_private_key_hex
from app.config import Settings, get_settings
from app.db.session import create_engine_for, create_session_factory
from app.domain.security import LoginRateLimiter

logger = logging.getLogger("medistore.licensing")

SECURITY_HEADERS: tuple[tuple[bytes, bytes], ...] = (
    (b"x-content-type-options", b"nosniff"),
    (b"x-frame-options", b"DENY"),
    (b"referrer-policy", b"no-referrer"),
    (b"strict-transport-security", b"max-age=31536000; includeSubDomains"),
    (b"permissions-policy", b"camera=(), microphone=(), geolocation=()"),
)


class SecurityHeadersMiddleware:
    """Add safe response headers to every response."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        async def send_with_headers(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = list(message.get("headers", []))
                present = {key.lower() for key, _value in headers}
                for name, value in SECURITY_HEADERS:
                    if name not in present:
                        headers.append((name, value))
                message = {**message, "headers": headers}
            await send(message)

        await self.app(scope, receive, send_with_headers)


def create_app(settings: Settings | None = None) -> FastAPI:
    """Build the licensing app. The signing key must be configured."""
    resolved = settings or get_settings()
    load_private_key_hex(resolved.signing_key_file, resolved.signing_key_hex)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        engine = create_engine_for(resolved)
        app.state.engine = engine
        app.state.session_factory = create_session_factory(engine)
        app.state.settings = resolved
        app.state.login_rate_limiter = LoginRateLimiter(resolved.login_rate_limit_per_minute)
        logger.info("Licensing service ready")
        try:
            yield
        finally:
            engine.dispose()

    app = FastAPI(
        title="Medistore Licensing Service",
        version="0.1.0",
        lifespan=lifespan,
        docs_url="/api/docs",
        openapi_url="/api/openapi.json",
    )
    app.state.settings = resolved
    app.state.login_rate_limiter = LoginRateLimiter(resolved.login_rate_limit_per_minute)
    register_error_handlers(app)
    app.add_middleware(SecurityHeadersMiddleware)
    if resolved.origin_list:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=resolved.origin_list,
            allow_credentials=False,
            allow_methods=["GET", "POST", "PATCH", "OPTIONS"],
            allow_headers=["Authorization", "Content-Type", "Accept"],
        )
    app.include_router(health_router)
    app.include_router(devices_router)
    app.include_router(admin_auth_router)
    app.include_router(admin_customers_router)
    app.include_router(admin_licences_router)
    app.include_router(admin_devices_router)
    app.include_router(admin_events_router)

    @app.get("/dashboard", include_in_schema=False)
    def dashboard_redirect() -> RedirectResponse:
        return RedirectResponse(url="/dashboard/")

    dist = resolved.dashboard_dist_dir
    if (dist / "index.html").is_file():
        app.mount("/dashboard", StaticFiles(directory=dist, html=True), name="dashboard")
    return app


app = create_app()
