"""Map domain errors to JSON HTTP responses with a stable code."""

from __future__ import annotations

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app.domain.errors import DomainError


def register_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(DomainError)
    async def _domain_error_handler(_request: Request, exc: DomainError) -> JSONResponse:
        content: dict[str, object] = {"detail": exc.message, "code": exc.code}
        content.update(exc.extra)
        return JSONResponse(status_code=exc.status_code, content=content)
