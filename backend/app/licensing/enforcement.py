"""Read-only enforcement for desktop business-write requests."""

from __future__ import annotations

import json
from typing import Any, cast

from sqlalchemy.orm import Session
from starlette.types import ASGIApp, Receive, Scope, Send

from app.licensing.state import local_status

ALLOWED_MUTATIONS = (
    "/auth",
    "/setup",
    "/licence",
    "/backups",
    "/system/diagnostics",
    "/updates/verify",
    "/health",
)


class LicensingWriteGuardMiddleware:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        read_only = False
        app = scope.get("app")
        app_state = cast(Any, getattr(app, "state", None))
        engine = getattr(app_state, "engine", None)
        settings = getattr(app_state, "settings", None)
        if engine is not None and settings is not None:
            try:
                with Session(engine) as session:
                    licence_status = local_status(
                        session,
                        settings.trial_days,
                        settings=settings,
                    )
                    app_state.licensing_status = licence_status
                    read_only = licence_status.read_only
            except Exception:
                read_only = False
        method = str(scope.get("method", "GET")).upper()
        path = str(scope.get("path", "/"))
        allowed = any(
            path == prefix or path.startswith(prefix + "/")
            for prefix in ALLOWED_MUTATIONS
        )
        if read_only and method not in {"GET", "HEAD", "OPTIONS"} and not allowed:
            body = json.dumps(
                {
                    "detail": (
                        "Licence enforcement is read-only. "
                        "Activate or renew the licence to continue."
                    ),
                    "code": "licence_read_only",
                }
            ).encode("utf-8")
            await send(
                {
                    "type": "http.response.start",
                    "status": 403,
                    "headers": [
                        (b"content-type", b"application/json"),
                        (b"content-length", str(len(body)).encode("ascii")),
                    ],
                }
            )
            await send({"type": "http.response.body", "body": body})
            return

        await self.app(scope, receive, send)
