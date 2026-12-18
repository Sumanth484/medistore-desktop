"""GST tax rate table endpoints. Reader: any signed-in user. Writer: owner only."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, status

from app.api.catalogue_schemas import TaxRateCreateRequest, TaxRateOut, TaxRateUpdateRequest
from app.api.deps import CurrentUser, DbSession, require_permission
from app.api.serializers import tax_rate_out
from app.domain.auth import AuthContext
from app.domain.permissions import PERM_ADMINISTER
from app.domain.tax_rates import create_tax_rate, list_tax_rates, update_tax_rate

router = APIRouter(prefix="/catalogue/tax-rates", tags=["catalogue"])

AdminUser = Annotated[AuthContext, Depends(require_permission(PERM_ADMINISTER))]


@router.get("", response_model=list[TaxRateOut])
def list_tax_rates_endpoint(_user: CurrentUser, session: DbSession) -> list[TaxRateOut]:
    return [tax_rate_out(rate) for rate in list_tax_rates(session)]


@router.post("", response_model=TaxRateOut, status_code=status.HTTP_201_CREATED)
def create_tax_rate_endpoint(
    payload: TaxRateCreateRequest, admin: AdminUser, session: DbSession
) -> TaxRateOut:
    rate = create_tax_rate(
        session,
        name=payload.name,
        rate_basis_points=payload.rate_basis_points,
        effective_from=payload.effective_from,
        effective_to=payload.effective_to,
        actor=admin.actor,
    )
    return tax_rate_out(rate)


@router.patch("/{rate_id}", response_model=TaxRateOut)
def update_tax_rate_endpoint(
    rate_id: uuid.UUID,
    payload: TaxRateUpdateRequest,
    admin: AdminUser,
    session: DbSession,
) -> TaxRateOut:
    fields = payload.model_fields_set
    rate = update_tax_rate(
        session,
        rate_id,
        name=payload.name,
        effective_to=payload.effective_to,
        set_effective_to="effective_to" in fields,
        actor=admin.actor,
    )
    return tax_rate_out(rate)
