"""Sales endpoints: finalised bills, held bills, payments and the H1 register."""

from __future__ import annotations

import uuid
from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, Response, status

from app.api.billing_schemas import (
    BillFinaliseRequest,
    H1RegisterRowOut,
    HeldBillRequest,
    SaleCreateRequest,
    SaleInvoiceOut,
    SaleReturnCreateRequest,
    SaleReturnOut,
)
from app.api.deps import CurrentUser, DbSession, require_permission
from app.api.serializers import (
    h1_register_rows_out,
    sale_invoice_out,
    sale_invoices_out,
    sale_return_out,
    sale_returns_out,
)
from app.common.clock import utc_now
from app.domain.auth import AuthContext
from app.domain.billing import (
    BillDraft,
    PaymentInput,
    SaleLineInput,
    SupervisorCredentials,
    create_and_finalise_bill,
    create_held_bill,
    discard_held_bill,
    finalise_bill,
    get_sale_invoice,
    h1_register,
    list_held_bills,
    list_sale_invoices,
    update_held_bill,
)
from app.domain.permissions import PERM_BILL_SALES, PERM_CANCEL_OR_REFUND
from app.domain.returns import (
    ReturnLineInput,
    get_sale_return,
    list_sale_returns,
    post_sale_return,
)

router = APIRouter(prefix="/sales", tags=["sales"])

BillUser = Annotated[AuthContext, Depends(require_permission(PERM_BILL_SALES))]
RefundUser = Annotated[AuthContext, Depends(require_permission(PERM_CANCEL_OR_REFUND))]


def _draft(
    payload: HeldBillRequest | SaleCreateRequest,
) -> BillDraft:
    return BillDraft(
        sale_date=payload.sale_date or utc_now().date(),
        lines=[
            SaleLineInput(
                product_id=line.product_id,
                quantity_base=line.quantity_base,
                unit_price_paise=line.unit_price_paise,
                batch_id=line.batch_id,
                discount_paise=line.discount_paise,
                batch_override_reason=line.batch_override_reason,
            )
            for line in payload.lines
        ],
        customer_id=payload.customer_id,
        customer_name=payload.customer_name,
        customer_phone=payload.customer_phone,
        customer_state=payload.customer_state,
        prescriber_name=payload.prescriber_name,
        prescriber_reg_no=payload.prescriber_reg_no,
        prescription_ref=payload.prescription_ref,
    )


def _payments(payload: SaleCreateRequest | BillFinaliseRequest) -> list[PaymentInput]:
    return [
        PaymentInput(mode=item.mode, amount_paise=item.amount_paise, reference=item.reference)
        for item in payload.payments
    ]


def _supervisor(
    payload: SaleCreateRequest | BillFinaliseRequest,
) -> SupervisorCredentials | None:
    if payload.supervisor_username is None or not payload.supervisor_username.strip():
        return None
    return SupervisorCredentials(
        username=payload.supervisor_username,
        password=payload.supervisor_password or "",
    )


@router.post("/invoices", response_model=SaleInvoiceOut, status_code=status.HTTP_201_CREATED)
def create_invoice_endpoint(
    payload: SaleCreateRequest, user: BillUser, session: DbSession
) -> SaleInvoiceOut:
    invoice = create_and_finalise_bill(
        session,
        _draft(payload),
        request_key=payload.request_key,
        payments=_payments(payload),
        actor=user.actor,
        role_name=user.role_name,
        permissions=user.permissions,
        supervisor=_supervisor(payload),
    )
    return sale_invoice_out(session, invoice)


@router.get("/invoices", response_model=list[SaleInvoiceOut])
def list_invoices_endpoint(
    _user: CurrentUser,
    session: DbSession,
    from_date: date | None = None,
    to_date: date | None = None,
) -> list[SaleInvoiceOut]:
    invoices = list_sale_invoices(session, from_date=from_date, to_date=to_date)
    return sale_invoices_out(session, invoices)


@router.get("/invoices/{invoice_id}", response_model=SaleInvoiceOut)
def get_invoice_endpoint(
    invoice_id: uuid.UUID, _user: CurrentUser, session: DbSession
) -> SaleInvoiceOut:
    return sale_invoice_out(session, get_sale_invoice(session, invoice_id))


@router.post("/held-bills", response_model=SaleInvoiceOut, status_code=status.HTTP_201_CREATED)
def create_held_bill_endpoint(
    payload: HeldBillRequest, user: BillUser, session: DbSession
) -> SaleInvoiceOut:
    invoice = create_held_bill(
        session,
        _draft(payload),
        request_key=payload.request_key,
        actor=user.actor,
    )
    return sale_invoice_out(session, invoice)


@router.get("/held-bills", response_model=list[SaleInvoiceOut])
def list_held_bills_endpoint(_user: CurrentUser, session: DbSession) -> list[SaleInvoiceOut]:
    return sale_invoices_out(session, list_held_bills(session))


@router.put("/held-bills/{bill_id}", response_model=SaleInvoiceOut)
def update_held_bill_endpoint(
    bill_id: uuid.UUID, payload: HeldBillRequest, user: BillUser, session: DbSession
) -> SaleInvoiceOut:
    invoice = update_held_bill(session, bill_id, _draft(payload), actor=user.actor)
    return sale_invoice_out(session, invoice)


@router.delete("/held-bills/{bill_id}", status_code=status.HTTP_204_NO_CONTENT)
def discard_held_bill_endpoint(bill_id: uuid.UUID, user: BillUser, session: DbSession) -> Response:
    discard_held_bill(session, bill_id, actor=user.actor)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/held-bills/{bill_id}/finalise", response_model=SaleInvoiceOut)
def finalise_held_bill_endpoint(
    bill_id: uuid.UUID, payload: BillFinaliseRequest, user: BillUser, session: DbSession
) -> SaleInvoiceOut:
    invoice = finalise_bill(
        session,
        bill_id,
        payments=_payments(payload),
        actor=user.actor,
        role_name=user.role_name,
        permissions=user.permissions,
        supervisor=_supervisor(payload),
    )
    return sale_invoice_out(session, invoice)


@router.get("/h1-register", response_model=list[H1RegisterRowOut])
def h1_register_endpoint(
    _user: CurrentUser,
    session: DbSession,
    from_date: date | None = None,
    to_date: date | None = None,
) -> list[H1RegisterRowOut]:
    return h1_register_rows_out(h1_register(session, from_date=from_date, to_date=to_date))


@router.post("/returns", response_model=SaleReturnOut, status_code=status.HTTP_201_CREATED)
def post_sale_return_endpoint(
    payload: SaleReturnCreateRequest, user: RefundUser, session: DbSession
) -> SaleReturnOut:
    sale_return = post_sale_return(
        session,
        request_key=payload.request_key,
        invoice_id=payload.invoice_id,
        return_date=payload.return_date or utc_now().date(),
        reason=payload.reason,
        refund_mode=payload.refund_mode,
        refund_reference=payload.refund_reference,
        lines=[
            ReturnLineInput(
                invoice_line_id=line.invoice_line_id,
                quantity_base=line.quantity_base,
                restock=line.restock,
            )
            for line in payload.lines
        ],
        actor=user.actor,
    )
    return sale_return_out(session, sale_return)


@router.get("/returns", response_model=list[SaleReturnOut])
def list_sale_returns_endpoint(
    _user: CurrentUser,
    session: DbSession,
    invoice_id: uuid.UUID | None = None,
    from_date: date | None = None,
    to_date: date | None = None,
) -> list[SaleReturnOut]:
    returns = list_sale_returns(
        session, invoice_id=invoice_id, from_date=from_date, to_date=to_date
    )
    return sale_returns_out(session, returns)


@router.get("/returns/{return_id}", response_model=SaleReturnOut)
def get_sale_return_endpoint(
    return_id: uuid.UUID, _user: CurrentUser, session: DbSession
) -> SaleReturnOut:
    return sale_return_out(session, get_sale_return(session, return_id))
