"""Document number series endpoints. Reader: any signed-in user. Writer: owner only."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, status

from app.api.catalogue_schemas import (
    NumberSeriesCreateRequest,
    NumberSeriesOut,
    NumberSeriesUpdateRequest,
)
from app.api.deps import CurrentUser, DbSession, require_permission
from app.api.serializers import number_series_out
from app.domain.auth import AuthContext
from app.domain.number_series import (
    create_number_series,
    list_number_series,
    update_number_series,
)
from app.domain.permissions import PERM_ADMINISTER

router = APIRouter(prefix="/catalogue/number-series", tags=["catalogue"])

AdminUser = Annotated[AuthContext, Depends(require_permission(PERM_ADMINISTER))]


@router.get("", response_model=list[NumberSeriesOut])
def list_number_series_endpoint(
    _user: CurrentUser, session: DbSession, doc_type: str | None = None
) -> list[NumberSeriesOut]:
    return [number_series_out(series) for series in list_number_series(session, doc_type)]


@router.post("", response_model=NumberSeriesOut, status_code=status.HTTP_201_CREATED)
def create_number_series_endpoint(
    payload: NumberSeriesCreateRequest, admin: AdminUser, session: DbSession
) -> NumberSeriesOut:
    series = create_number_series(
        session,
        doc_type=payload.doc_type,
        financial_year=payload.financial_year,
        prefix=payload.prefix,
        next_number=payload.next_number,
        width=payload.width,
        actor=admin.actor,
    )
    return number_series_out(series)


@router.patch("/{series_id}", response_model=NumberSeriesOut)
def update_number_series_endpoint(
    series_id: uuid.UUID,
    payload: NumberSeriesUpdateRequest,
    admin: AdminUser,
    session: DbSession,
) -> NumberSeriesOut:
    series = update_number_series(
        session,
        series_id,
        prefix=payload.prefix,
        width=payload.width,
        next_number=payload.next_number,
        actor=admin.actor,
    )
    return number_series_out(series)
