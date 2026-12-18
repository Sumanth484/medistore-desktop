"""Supplier and purchase endpoints: suppliers, invoices, payments, returns and dues."""

from __future__ import annotations

import uuid
from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, Query, status

from app.api.deps import CurrentUser, DbSession, require_permission
from app.api.purchases_schemas import (
    PurchaseInvoiceCreateRequest,
    PurchaseInvoiceOut,
    PurchaseReturnCreateRequest,
    PurchaseReturnOut,
    SupplierAgeingOut,
    SupplierCreateRequest,
    SupplierOut,
    SupplierPaymentCreateRequest,
    SupplierPaymentOut,
    SupplierUpdateRequest,
)
from app.api.serializers import (
    purchase_invoice_out,
    purchase_invoices_out,
    purchase_return_out,
    purchase_returns_out,
    supplier_ageing_out,
    supplier_out,
    supplier_payment_out,
    suppliers_out,
)
from app.domain.auth import AuthContext
from app.domain.permissions import PERM_POST_PURCHASES
from app.domain.purchases import (
    PurchaseLineInput,
    ReturnLineInput,
    create_supplier,
    get_purchase_invoice,
    get_supplier,
    list_purchase_invoices,
    list_purchase_returns,
    list_supplier_payments,
    list_suppliers,
    post_purchase_invoice,
    post_purchase_return,
    record_supplier_payment,
    supplier_ageing,
    update_supplier,
)

suppliers_router = APIRouter(prefix="/suppliers", tags=["suppliers"])
purchases_router = APIRouter(prefix="/purchases", tags=["purchases"])

PurchaseUser = Annotated[AuthContext, Depends(require_permission(PERM_POST_PURCHASES))]


@suppliers_router.get("", response_model=list[SupplierOut])
def list_suppliers_endpoint(
    _user: CurrentUser,
    session: DbSession,
    search: Annotated[str | None, Query(max_length=120)] = None,
    include_inactive: bool = False,
) -> list[SupplierOut]:
    suppliers = list_suppliers(session, search=search, include_inactive=include_inactive)
    return suppliers_out(session, suppliers)


@suppliers_router.post("", response_model=SupplierOut, status_code=status.HTTP_201_CREATED)
def create_supplier_endpoint(
    payload: SupplierCreateRequest, user: PurchaseUser, session: DbSession
) -> SupplierOut:
    supplier = create_supplier(
        session,
        name=payload.name,
        phone=payload.phone,
        gstin=payload.gstin,
        address=payload.address,
        actor=user.actor,
    )
    return supplier_out(session, supplier)


@suppliers_router.get("/{supplier_id}", response_model=SupplierOut)
def get_supplier_endpoint(
    supplier_id: uuid.UUID, _user: CurrentUser, session: DbSession
) -> SupplierOut:
    return supplier_out(session, get_supplier(session, supplier_id))


@suppliers_router.patch("/{supplier_id}", response_model=SupplierOut)
def update_supplier_endpoint(
    supplier_id: uuid.UUID,
    payload: SupplierUpdateRequest,
    user: PurchaseUser,
    session: DbSession,
) -> SupplierOut:
    fields = payload.model_fields_set
    supplier = update_supplier(
        session,
        supplier_id,
        name=payload.name,
        phone=payload.phone,
        clear_phone="phone" in fields and payload.phone is None,
        gstin=payload.gstin,
        clear_gstin="gstin" in fields and payload.gstin is None,
        address=payload.address,
        clear_address="address" in fields and payload.address is None,
        is_active=payload.is_active,
        actor=user.actor,
    )
    return supplier_out(session, supplier)


@suppliers_router.get("/{supplier_id}/payments", response_model=list[SupplierPaymentOut])
def list_supplier_payments_endpoint(
    supplier_id: uuid.UUID, _user: CurrentUser, session: DbSession
) -> list[SupplierPaymentOut]:
    return [
        supplier_payment_out(payment) for payment in list_supplier_payments(session, supplier_id)
    ]


@suppliers_router.post(
    "/{supplier_id}/payments",
    response_model=SupplierPaymentOut,
    status_code=status.HTTP_201_CREATED,
)
def record_supplier_payment_endpoint(
    supplier_id: uuid.UUID,
    payload: SupplierPaymentCreateRequest,
    user: PurchaseUser,
    session: DbSession,
) -> SupplierPaymentOut:
    payment = record_supplier_payment(
        session,
        supplier_id=supplier_id,
        amount_paise=payload.amount_paise,
        paid_on=payload.paid_on,
        mode=payload.mode,
        reference=payload.reference,
        note=payload.note,
        actor=user.actor,
    )
    return supplier_payment_out(payment)


@purchases_router.get("/invoices", response_model=list[PurchaseInvoiceOut])
def list_purchase_invoices_endpoint(
    _user: CurrentUser,
    session: DbSession,
    supplier_id: uuid.UUID | None = None,
    from_date: date | None = None,
    to_date: date | None = None,
) -> list[PurchaseInvoiceOut]:
    invoices = list_purchase_invoices(
        session, supplier_id=supplier_id, from_date=from_date, to_date=to_date
    )
    return purchase_invoices_out(session, invoices)


@purchases_router.post(
    "/invoices", response_model=PurchaseInvoiceOut, status_code=status.HTTP_201_CREATED
)
def post_purchase_invoice_endpoint(
    payload: PurchaseInvoiceCreateRequest, user: PurchaseUser, session: DbSession
) -> PurchaseInvoiceOut:
    invoice = post_purchase_invoice(
        session,
        supplier_id=payload.supplier_id,
        supplier_invoice_no=payload.supplier_invoice_no,
        invoice_date=payload.invoice_date,
        lines=[
            PurchaseLineInput(
                product_id=line.product_id,
                batch_no=line.batch_no,
                expiry_date=line.expiry_date,
                mrp_paise=line.mrp_paise,
                quantity_base=line.quantity_base,
                free_qty_base=line.free_qty_base,
                purchase_rate_paise=line.purchase_rate_paise,
                gst_rate_basis_points=line.gst_rate_basis_points,
            )
            for line in payload.lines
        ],
        actor=user.actor,
    )
    return purchase_invoice_out(session, invoice)


@purchases_router.get("/invoices/{invoice_id}", response_model=PurchaseInvoiceOut)
def get_purchase_invoice_endpoint(
    invoice_id: uuid.UUID, _user: CurrentUser, session: DbSession
) -> PurchaseInvoiceOut:
    return purchase_invoice_out(session, get_purchase_invoice(session, invoice_id))


@purchases_router.get("/returns", response_model=list[PurchaseReturnOut])
def list_purchase_returns_endpoint(
    _user: CurrentUser,
    session: DbSession,
    supplier_id: uuid.UUID | None = None,
) -> list[PurchaseReturnOut]:
    return purchase_returns_out(session, list_purchase_returns(session, supplier_id=supplier_id))


@purchases_router.post(
    "/returns", response_model=PurchaseReturnOut, status_code=status.HTTP_201_CREATED
)
def post_purchase_return_endpoint(
    payload: PurchaseReturnCreateRequest, user: PurchaseUser, session: DbSession
) -> PurchaseReturnOut:
    purchase_return = post_purchase_return(
        session,
        invoice_id=payload.invoice_id,
        return_date=payload.return_date,
        reason=payload.reason,
        lines=[
            ReturnLineInput(invoice_line_id=line.invoice_line_id, quantity_base=line.quantity_base)
            for line in payload.lines
        ],
        actor=user.actor,
    )
    return purchase_return_out(session, purchase_return)


@purchases_router.get("/dues", response_model=list[SupplierAgeingOut])
def supplier_dues_endpoint(
    _user: CurrentUser,
    session: DbSession,
    as_of: date | None = None,
) -> list[SupplierAgeingOut]:
    day = as_of or date.today()
    return [supplier_ageing_out(item, as_of=day) for item in supplier_ageing(session, as_of=day)]
