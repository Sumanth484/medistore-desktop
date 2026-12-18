"""First-run setup endpoint. Creates the owner account on a clean database."""

from __future__ import annotations

from fastapi import APIRouter, status

from app.api.deps import DbSession
from app.api.schemas import OwnerSetupRequest, UserOut
from app.api.serializers import user_out
from app.domain.auth import create_first_owner

router = APIRouter(prefix="/setup", tags=["setup"])


@router.post("/owner", response_model=UserOut, status_code=status.HTTP_201_CREATED)
def setup_owner_endpoint(payload: OwnerSetupRequest, session: DbSession) -> UserOut:
    user = create_first_owner(
        session,
        username=payload.username,
        full_name=payload.full_name,
        password=payload.password,
    )
    return user_out(session, user)
