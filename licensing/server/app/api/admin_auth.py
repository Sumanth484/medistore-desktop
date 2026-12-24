"""Admin login, logout and current-admin endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from app.api.deps import Admin, DbSession
from app.api.schemas import AdminLoginRequest
from app.common.clock import utc_now
from app.common.signing import utc_iso
from app.config import Settings
from app.domain.admin_auth import login as admin_login
from app.domain.admin_auth import logout as admin_logout
from app.domain.errors import RateLimitedError
from app.domain.security import LoginRateLimiter

router = APIRouter(prefix="/api/v1/admin/auth", tags=["admin-auth"])


def _settings(request: Request) -> Settings:
    resolved: Settings = request.app.state.settings
    return resolved


def _limiter(request: Request) -> LoginRateLimiter:
    limiter: LoginRateLimiter = request.app.state.login_rate_limiter
    return limiter


@router.post("/login")
def login_endpoint(
    payload: AdminLoginRequest, request: Request, session: DbSession
) -> JSONResponse:
    client = request.client.host if request.client is not None else "unknown"
    limiter_key = f"{payload.username.strip().lower()}|{client}"
    limiter = _limiter(request)
    if not limiter.check(limiter_key):
        raise RateLimitedError("Too many sign-in attempts. Wait one minute and try again.")
    limiter.record(limiter_key)
    result = admin_login(
        session,
        username=payload.username,
        password=payload.password,
        settings=_settings(request),
    )
    limiter.clear(limiter_key)
    content: dict[str, object] = {
        "token": result.token,
        "expires_at": utc_iso(result.expires_at),
        "admin": {
            "id": str(result.admin.admin_id),
            "username": result.admin.username,
            "full_name": result.admin.full_name,
        },
    }
    return JSONResponse(content=content)


@router.post("/logout")
def logout_endpoint(request: Request, session: DbSession) -> dict[str, bool]:
    header = request.headers.get("Authorization", "")
    _scheme, _, token = header.partition(" ")
    if token.strip():
        admin_logout(session, token.strip(), now=utc_now())
    return {"ok": True}


@router.get("/me")
def me_endpoint(admin: Admin) -> dict[str, object]:
    return {
        "id": str(admin.admin_id),
        "username": admin.username,
        "full_name": admin.full_name,
    }


def _unused(_session: Session) -> None:
    return None
