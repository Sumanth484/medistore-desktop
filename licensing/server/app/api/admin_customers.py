"""Admin customer endpoints."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Query, status

from app.api.deps import Admin, DbSession
from app.api.schemas import CustomerCreateRequest, CustomerPatchRequest
from app.api.serializers import customer_out
from app.domain import customers as service
from app.domain.errors import InvalidInputError

router = APIRouter(prefix="/api/v1/admin/customers", tags=["admin-customers"])


@router.get("")
def list_customers_endpoint(
    _admin: Admin,
    session: DbSession,
    search: str | None = Query(default=None, max_length=200),
    is_active: bool | None = Query(default=None),
) -> list[dict[str, object]]:
    rows = service.list_customers(session, search=search, is_active=is_active)
    return [customer_out(customer, count) for customer, count in rows]


@router.post("", status_code=status.HTTP_201_CREATED)
def create_customer_endpoint(
    payload: CustomerCreateRequest, admin: Admin, session: DbSession
) -> dict[str, object]:
    customer = service.create_customer(
        session,
        admin=admin,
        name=payload.name,
        contact_name=payload.contact_name,
        phone=payload.phone,
        email=payload.email,
        address=payload.address,
        notes=payload.notes,
    )
    return customer_out(customer, 0)


@router.get("/{customer_id}")
def get_customer_endpoint(
    customer_id: uuid.UUID, _admin: Admin, session: DbSession
) -> dict[str, object]:
    customer = service.get_customer(session, customer_id)
    return customer_out(customer)


@router.patch("/{customer_id}")
def patch_customer_endpoint(
    customer_id: uuid.UUID,
    payload: CustomerPatchRequest,
    admin: Admin,
    session: DbSession,
) -> dict[str, object]:
    changes = payload.model_dump(exclude_unset=True)
    if not changes:
        raise InvalidInputError("No fields to update.")
    customer = service.update_customer(
        session,
        admin=admin,
        customer_id=customer_id,
        changes=changes,
    )
    return customer_out(customer)
