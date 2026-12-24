"""Shared API dependencies: database session and admin bearer authentication."""

from __future__ import annotations

from collections.abc import Iterator
from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy.orm import Session, sessionmaker

from app.domain.admin_auth import AdminContext, authenticate
from app.domain.errors import AuthError


def get_db(request: Request) -> Iterator[Session]:
    factory: sessionmaker[Session] = request.app.state.session_factory
    with factory() as session:
        yield session


DbSession = Annotated[Session, Depends(get_db)]


def get_bearer_token(request: Request) -> str:
    header = request.headers.get("Authorization", "")
    scheme, _, token = header.partition(" ")
    if scheme.lower() != "bearer" or not token.strip():
        raise AuthError("Admin sign in required.", code="unauthorized")
    return token.strip()


def get_admin(session: DbSession, token: Annotated[str, Depends(get_bearer_token)]) -> AdminContext:
    return authenticate(session, token)


Admin = Annotated[AdminContext, Depends(get_admin)]
