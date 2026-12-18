"""Request ID middleware: one random ID per request, returned in a response header."""

from __future__ import annotations

import secrets

from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.requests import Request
from starlette.responses import Response

REQUEST_ID_HEADER = "X-Request-ID"


def new_request_id() -> str:
    """Return a random request ID: 32 hex characters."""
    return secrets.token_hex(16)


class RequestIdMiddleware(BaseHTTPMiddleware):
    """Attach a request ID to request.state and to the X-Request-ID response header."""

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        request_id = new_request_id()
        request.state.request_id = request_id
        response = await call_next(request)
        response.headers[REQUEST_ID_HEADER] = request_id
        return response
