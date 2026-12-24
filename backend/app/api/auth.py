"""Login, logout, session unlock and current-user endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Request, Response, status

from app.api.deps import BearerToken, CurrentUser, DbSession
from app.api.schemas import (
    ChangePasswordRequest,
    LoginRequest,
    LoginResponse,
    UnlockRequest,
    UserInfo,
)
from app.api.serializers import user_info
from app.config import Settings
from app.domain.auth import authenticate, change_password, login, logout, unlock_session

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/login", response_model=LoginResponse)
def login_endpoint(payload: LoginRequest, request: Request, session: DbSession) -> LoginResponse:
    settings: Settings = request.app.state.settings
    result = login(session, payload.username, payload.password, settings)
    return LoginResponse(
        token=result.token,
        expires_at=result.context.expires_at,
        user=user_info(result.context),
    )


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout_endpoint(session: DbSession, token: BearerToken) -> Response:
    logout(session, token)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/me", response_model=UserInfo)
def me_endpoint(context: CurrentUser) -> UserInfo:
    return user_info(context)


@router.post("/unlock", response_model=UserInfo)
def unlock_endpoint(
    payload: UnlockRequest, request: Request, session: DbSession, token: BearerToken
) -> UserInfo:
    settings: Settings = request.app.state.settings
    context = unlock_session(session, token, payload.password, settings)
    return user_info(context)


@router.post("/change-password", response_model=UserInfo)
def change_password_endpoint(
    payload: ChangePasswordRequest,
    request: Request,
    session: DbSession,
    token: BearerToken,
    context: CurrentUser,
) -> UserInfo:
    settings: Settings = request.app.state.settings
    change_password(
        session,
        context.user_id,
        payload.current_password,
        payload.new_password,
        keep_session_id=context.session_id,
        actor=context.actor,
    )
    updated = authenticate(session, token, settings)
    return user_info(updated)
