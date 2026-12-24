"""Expected service errors. The API layer maps them to HTTP status codes."""

from __future__ import annotations


class DomainError(Exception):
    """Base class for expected business errors."""

    status_code: int = 400
    code: str = "request_failed"

    def __init__(self, message: str, *, code: str | None = None, **extra: object) -> None:
        super().__init__(message)
        self.message = message
        if code is not None:
            self.code = code
        self.extra: dict[str, object] = extra


class InvalidInputError(DomainError):
    status_code = 422
    code = "invalid_input"


class NotFoundError(DomainError):
    status_code = 404
    code = "not_found"


class AuthError(DomainError):
    status_code = 401
    code = "unauthorized"


class PermissionDeniedError(DomainError):
    status_code = 403
    code = "forbidden"


class ConflictError(DomainError):
    status_code = 409
    code = "conflict"


class AccountLockedError(DomainError):
    status_code = 423
    code = "account_locked"


class RateLimitedError(DomainError):
    status_code = 429
    code = "rate_limited"
