"""Shared API dependencies: database session, bearer token and permission checks."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from typing import Annotated

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from app.config import Settings
from app.domain.auth import AuthContext, authenticate
from app.domain.errors import PermissionDeniedError


def get_db(request: Request) -> Iterator[Session]:
    engine: Engine = request.app.state.engine
    with Session(engine) as session:
        yield session


DbSession = Annotated[Session, Depends(get_db)]


def get_bearer_token(request: Request) -> str:
    header = request.headers.get("Authorization", "")
    scheme, _, token = header.partition(" ")
    if scheme.lower() != "bearer" or not token.strip():
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Sign in required.")
    return token.strip()


BearerToken = Annotated[str, Depends(get_bearer_token)]


def get_current_user(request: Request, session: DbSession, token: BearerToken) -> AuthContext:
    settings: Settings = request.app.state.settings
    return authenticate(session, token, settings)


CurrentUser = Annotated[AuthContext, Depends(get_current_user)]


def require_permission(code: str) -> Callable[[AuthContext], AuthContext]:
    """Return a dependency that needs the given permission code."""

    def dependency(context: CurrentUser) -> AuthContext:
        if code not in context.permissions:
            raise PermissionDeniedError("You do not have permission for this action.")
        return context

    return dependency
