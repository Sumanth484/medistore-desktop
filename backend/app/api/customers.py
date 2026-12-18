"""Customer endpoints: master records, credit ledger, collections and ageing."""

from __future__ import annotations

import uuid
from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, Query, status

from app.api.customers_schemas import (
    CustomerAgeingOut,
    CustomerCreateRequest,
    CustomerLedgerOut,
    CustomerOut,
    CustomerPaymentCreateRequest,
    CustomerPaymentOut,
    CustomerUpdateRequest,
)
from app.api.deps import CurrentUser, DbSession, require_permission
from app.api.serializers import (
    customer_ageing_out,
    customer_ledger_entries_out,
    customer_out,
    customer_payment_out,
    customers_out,
)
from app.domain.auth import AuthContext
from app.domain.customers import (
    create_customer,
    customer_ageing,
    customer_ledger_entries,
    get_customer,
    list_customer_payments,
    list_customers,
    record_customer_payment,
    update_customer,
)
from app.domain.permissions import PERM_BILL_SALES

router = APIRouter(prefix="/customers", tags=["customers"])

CustomerUser = Annotated[AuthContext, Depends(require_permission(PERM_BILL_SALES))]


@router.get("", response_model=list[CustomerOut])
def list_customers_endpoint(
    _user: CurrentUser,
    session: DbSession,
    search: Annotated[str | None, Query(max_length=120)] = None,
    include_inactive: bool = False,
) -> list[CustomerOut]:
    return customers_out(
        session, list_customers(session, search=search, include_inactive=include_inactive)
    )


@router.post("", response_model=CustomerOut, status_code=status.HTTP_201_CREATED)
def create_customer_endpoint(
    payload: CustomerCreateRequest, user: CustomerUser, session: DbSession
) -> CustomerOut:
    customer = create_customer(
        session,
        name=payload.name,
        phone=payload.phone,
        credit_limit_paise=payload.credit_limit_paise,
        actor=user.actor,
    )
    return customer_out(session, customer)


@router.get("/ageing", response_model=list[CustomerAgeingOut])
def customer_ageing_endpoint(
    _user: CurrentUser,
    session: DbSession,
    as_of: date | None = None,
) -> list[CustomerAgeingOut]:
    day = as_of or date.today()
    return [customer_ageing_out(item, as_of=day) for item in customer_ageing(session, as_of=day)]


@router.get("/{customer_id}", response_model=CustomerOut)
def get_customer_endpoint(
    customer_id: uuid.UUID, _user: CurrentUser, session: DbSession
) -> CustomerOut:
    return customer_out(session, get_customer(session, customer_id))


@router.patch("/{customer_id}", response_model=CustomerOut)
def update_customer_endpoint(
    customer_id: uuid.UUID,
    payload: CustomerUpdateRequest,
    user: CustomerUser,
    session: DbSession,
) -> CustomerOut:
    customer = update_customer(
        session,
        customer_id,
        name=payload.name,
        phone=payload.phone,
        credit_limit_paise=payload.credit_limit_paise,
        is_active=payload.is_active,
        actor=user.actor,
    )
    return customer_out(session, customer)


@router.get("/{customer_id}/ledger", response_model=list[CustomerLedgerOut])
def customer_ledger_endpoint(
    customer_id: uuid.UUID,
    _user: CurrentUser,
    session: DbSession,
    limit: Annotated[int, Query(ge=1, le=500)] = 100,
) -> list[CustomerLedgerOut]:
    return customer_ledger_entries_out(customer_ledger_entries(session, customer_id, limit=limit))


@router.get("/{customer_id}/payments", response_model=list[CustomerPaymentOut])
def list_customer_payments_endpoint(
    customer_id: uuid.UUID, _user: CurrentUser, session: DbSession
) -> list[CustomerPaymentOut]:
    return [
        customer_payment_out(payment) for payment in list_customer_payments(session, customer_id)
    ]


@router.post(
    "/{customer_id}/payments",
    response_model=CustomerPaymentOut,
    status_code=status.HTTP_201_CREATED,
)
def record_customer_payment_endpoint(
    customer_id: uuid.UUID,
    payload: CustomerPaymentCreateRequest,
    user: CustomerUser,
    session: DbSession,
) -> CustomerPaymentOut:
    payment = record_customer_payment(
        session,
        customer_id=customer_id,
        amount_paise=payload.amount_paise,
        received_on=payload.received_on,
        mode=payload.mode,
        reference=payload.reference,
        note=payload.note,
        actor=user.actor,
    )
    return customer_payment_out(payment)
