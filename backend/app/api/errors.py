"""Map domain errors to HTTP responses."""

from __future__ import annotations

from fastapi import FastAPI, Request, status
from fastapi.responses import JSONResponse

from app.domain.errors import (
    AccountDisabledError,
    AccountLockedError,
    AlreadyInitializedError,
    DomainError,
    DuplicateUsernameError,
    InvalidCredentialsError,
    InvalidInputError,
    NotFoundError,
    PermissionDeniedError,
    PrinterNotConfiguredError,
    PrinterOfflineError,
    PrinterQueueUnavailableError,
    PrintSubmissionError,
    SessionInvalidError,
    SessionLockedError,
)

_STATUS_BY_ERROR: dict[type[DomainError], int] = {
    InvalidInputError: status.HTTP_422_UNPROCESSABLE_CONTENT,
    NotFoundError: status.HTTP_404_NOT_FOUND,
    AlreadyInitializedError: status.HTTP_409_CONFLICT,
    DuplicateUsernameError: status.HTTP_409_CONFLICT,
    InvalidCredentialsError: status.HTTP_401_UNAUTHORIZED,
    AccountDisabledError: status.HTTP_403_FORBIDDEN,
    AccountLockedError: status.HTTP_423_LOCKED,
    SessionInvalidError: status.HTTP_401_UNAUTHORIZED,
    SessionLockedError: status.HTTP_423_LOCKED,
    PermissionDeniedError: status.HTTP_403_FORBIDDEN,
    PrinterNotConfiguredError: status.HTTP_422_UNPROCESSABLE_CONTENT,
    PrinterQueueUnavailableError: status.HTTP_503_SERVICE_UNAVAILABLE,
    PrinterOfflineError: status.HTTP_503_SERVICE_UNAVAILABLE,
    PrintSubmissionError: status.HTTP_503_SERVICE_UNAVAILABLE,
}


def register_error_handlers(app: FastAPI) -> None:
    """Return a JSON body with a detail message for every domain error."""

    @app.exception_handler(DomainError)
    async def _domain_error_handler(_request: Request, exc: DomainError) -> JSONResponse:
        status_code = _STATUS_BY_ERROR.get(type(exc), status.HTTP_400_BAD_REQUEST)
        return JSONResponse(status_code=status_code, content={"detail": str(exc)})
