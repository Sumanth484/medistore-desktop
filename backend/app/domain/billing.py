"""Billing: sales invoices, held bills, split payments, GST split and prescriptions.

Selling prices are tax-inclusive (the MRP includes GST). A line discount lowers
the taxable value. Each line picks the earliest-expiry batch with stock (FEFO);
another batch needs a reason. Stock moves on finalisation only. A finalised
invoice never changes. A held bill can be changed or discarded, and finalising
it gives it an invoice number from the sales number series for that financial
year.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.audit.service import (
    ACTION_BILL_DISCARDED,
    ACTION_BILL_HELD,
    ACTION_BILL_HELD_UPDATED,
    ACTION_SALE_FINALISED,
    Actor,
    append_audit_entry,
)
from app.common.clock import utc_now
from app.common.security import verify_password
from app.db.models import (
    Batch,
    Customer,
    Product,
    RolePermission,
    SaleInvoice,
    SaleInvoiceLine,
    SalePayment,
    User,
)
from app.db.transaction import immediate_transaction
from app.domain.credit import ENTRY_SALE, customer_balance, post_credit_entry
from app.domain.errors import InvalidInputError, NotFoundError, PermissionDeniedError
from app.domain.number_series import current_financial_year, take_next_number
from app.domain.permissions import PERM_DISCOUNT_ABOVE_LIMIT, PERM_SELL_SCHEDULED
from app.domain.shop_settings import SettingGroup, get_setting_group
from app.domain.stock import record_movement

PAYMENT_MODES = frozenset({"cash", "card", "upi", "bank", "cheque", "other"})
SCHEDULED = frozenset({"H", "H1", "X"})
SALES_DOC_TYPE = "sales_invoice"
DISCOUNT_LIMITS_BASIS_POINTS: dict[str, int | None] = {
    "Owner": None,
    "Manager": None,
    "Pharmacist": 2000,
    "Cashier": 1000,
}
DEFAULT_DISCOUNT_LIMIT_BASIS_POINTS = 1000


@dataclass(frozen=True)
class SaleLineInput:
    product_id: uuid.UUID
    quantity_base: int
    unit_price_paise: int
    batch_id: uuid.UUID | None = None
    discount_paise: int = 0
    batch_override_reason: str | None = None


@dataclass(frozen=True)
class PaymentInput:
    mode: str
    amount_paise: int
    reference: str | None = None


@dataclass(frozen=True)
class BillDraft:
    sale_date: date
    lines: list[SaleLineInput]
    customer_id: uuid.UUID | None = None
    customer_name: str | None = None
    customer_phone: str | None = None
    customer_state: str | None = None
    prescriber_name: str | None = None
    prescriber_reg_no: str | None = None
    prescription_ref: str | None = None


@dataclass(frozen=True)
class SupervisorCredentials:
    username: str
    password: str


@dataclass(frozen=True)
class H1RegisterRow:
    invoice_id: uuid.UUID
    invoice_no: str
    sale_date: date
    product_name: str
    batch_no: str
    expiry_date: date
    quantity_base: int
    patient_name: str | None
    prescriber_name: str | None
    prescriber_reg_no: str | None


@dataclass(frozen=True)
class _DraftText:
    customer_name: str | None
    customer_phone: str | None
    customer_state: str | None
    prescriber_name: str | None
    prescriber_reg_no: str | None
    prescription_ref: str | None


@dataclass(frozen=True)
class _PreparedLine:
    product_id: uuid.UUID
    batch_id: uuid.UUID
    product_name: str
    batch_no: str
    expiry_date: date
    schedule: str | None
    hsn_code: str | None
    quantity_base: int
    mrp_paise: int
    unit_price_paise: int
    discount_paise: int
    gst_rate_basis_points: int
    gross_paise: int
    taxable_paise: int
    tax_paise: int
    cgst_paise: int
    sgst_paise: int
    igst_paise: int
    total_paise: int
    batch_override_reason: str | None


@dataclass(frozen=True)
class _Totals:
    gross_paise: int
    discount_paise: int
    taxable_paise: int
    tax_paise: int
    cgst_paise: int
    sgst_paise: int
    igst_paise: int
    total_paise: int


def _clean_text(value: str, label: str, max_length: int) -> str:
    cleaned = value.strip()
    if not cleaned:
        raise InvalidInputError(f"{label} must not be empty.")
    if len(cleaned) > max_length:
        raise InvalidInputError(f"{label} must have {max_length} characters or fewer.")
    return cleaned


def _clean_optional(value: str | None, label: str, max_length: int) -> str | None:
    if value is None:
        return None
    cleaned = value.strip()
    if not cleaned:
        return None
    if len(cleaned) > max_length:
        raise InvalidInputError(f"{label} must have {max_length} characters or fewer.")
    return cleaned


def _check_whole(value: int, label: str, *, minimum: int) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise InvalidInputError(f"{label} must be a whole number.")
    if value < minimum:
        raise InvalidInputError(f"{label} must be {minimum} or more.")
    return value


def discount_limit_basis_points(role_name: str, permissions: frozenset[str]) -> int | None:
    """Return the bill discount limit in basis points. None means no limit."""
    if PERM_DISCOUNT_ABOVE_LIMIT in permissions:
        return None
    if role_name in DISCOUNT_LIMITS_BASIS_POINTS:
        return DISCOUNT_LIMITS_BASIS_POINTS[role_name]
    return DEFAULT_DISCOUNT_LIMIT_BASIS_POINTS


def _validate_request_key(request_key: str) -> str:
    return _clean_text(request_key, "Request key", 64)


def _clean_draft(draft: BillDraft) -> _DraftText:
    return _DraftText(
        customer_name=_clean_optional(draft.customer_name, "Customer name", 120),
        customer_phone=_clean_optional(draft.customer_phone, "Customer phone", 30),
        customer_state=_clean_optional(draft.customer_state, "Customer state", 80),
        prescriber_name=_clean_optional(draft.prescriber_name, "Prescriber name", 120),
        prescriber_reg_no=_clean_optional(
            draft.prescriber_reg_no, "Prescriber registration number", 60
        ),
        prescription_ref=_clean_optional(draft.prescription_ref, "Prescription reference", 60),
    )


def _resolve_customer(session: Session, customer_id: uuid.UUID | None) -> uuid.UUID | None:
    if customer_id is None:
        return None
    customer = session.get(Customer, customer_id)
    if customer is None:
        raise NotFoundError("Customer not found.")
    if not customer.is_active:
        raise InvalidInputError("Customer is not active.")
    return customer.id


def _apply_text(invoice: SaleInvoice, text: _DraftText, *, inter_state: bool) -> None:
    invoice.customer_name = text.customer_name
    invoice.customer_phone = text.customer_phone
    invoice.customer_state = text.customer_state
    invoice.prescriber_name = text.prescriber_name
    invoice.prescriber_reg_no = text.prescriber_reg_no
    invoice.prescription_ref = text.prescription_ref
    invoice.inter_state = inter_state


def _is_inter_state(session: Session, customer_state: str | None) -> bool:
    if customer_state is None or not customer_state.strip():
        return False
    shop_state = get_setting_group(session, SettingGroup.SHOP_PROFILE).state.strip()
    if not shop_state:
        return False
    return customer_state.strip().lower() != shop_state.lower()


def _fefo_batch(session: Session, product_id: uuid.UUID, sale_date: date) -> Batch | None:
    """Earliest-expiry batch with stock that is not expired on the sale date."""
    return session.scalar(
        select(Batch)
        .where(
            Batch.product_id == product_id,
            Batch.qty_on_hand > 0,
            Batch.expiry_date >= sale_date,
            Batch.is_quarantined.is_(False),
        )
        .order_by(Batch.expiry_date, Batch.batch_no, Batch.id)
        .limit(1)
    )


def _split_tax(net_paise: int, rate_basis_points: int, *, inter_state: bool) -> tuple[int, ...]:
    """Return taxable, tax, cgst, sgst and igst for a tax-inclusive line amount."""
    divisor = 10000 + rate_basis_points
    taxable = (net_paise * 10000 + divisor // 2) // divisor
    tax = net_paise - taxable
    if inter_state:
        return taxable, tax, 0, 0, tax
    cgst = tax // 2
    return taxable, tax, cgst, tax - cgst, 0


def _prepare_lines(session: Session, draft: BillDraft, *, inter_state: bool) -> list[_PreparedLine]:
    if not draft.lines:
        raise InvalidInputError("Bill needs at least one line.")
    prepared: list[_PreparedLine] = []
    for line in draft.lines:
        product = session.get(Product, line.product_id)
        if product is None:
            raise NotFoundError("Product not found.")
        if not product.is_active:
            raise InvalidInputError(f"Product {product.name} is not active.")
        _check_whole(line.quantity_base, "Quantity", minimum=1)
        _check_whole(line.unit_price_paise, "Unit price", minimum=0)
        _check_whole(line.discount_paise, "Discount", minimum=0)
        default_batch = _fefo_batch(session, product.id, draft.sale_date)
        override_reason: str | None = None
        if line.batch_id is None:
            if default_batch is None:
                raise InvalidInputError(f"No batch with stock is available for {product.name}.")
            batch = default_batch
        else:
            found = session.get(Batch, line.batch_id)
            if found is None:
                raise NotFoundError("Batch not found.")
            if found.product_id != product.id:
                raise InvalidInputError("Batch does not belong to this product.")
            if found.expiry_date < draft.sale_date:
                raise InvalidInputError(f"Batch {found.batch_no} is expired.")
            if found.is_quarantined:
                raise InvalidInputError(f"Batch {found.batch_no} is quarantined.")
            if found.qty_on_hand <= 0:
                raise InvalidInputError(f"Batch {found.batch_no} has no stock.")
            batch = found
            if default_batch is not None and batch.id != default_batch.id:
                override_reason = _clean_text(
                    line.batch_override_reason or "", "Batch override reason", 200
                )
        if line.unit_price_paise > batch.mrp_paise:
            raise InvalidInputError(
                f"Selling price cannot be more than the MRP of batch {batch.batch_no}."
            )
        gross = line.quantity_base * line.unit_price_paise
        if line.discount_paise > gross:
            raise InvalidInputError("Discount cannot be more than the line amount.")
        net = gross - line.discount_paise
        rate = product.gst_rate_basis_points
        taxable, tax, cgst, sgst, igst = _split_tax(net, rate, inter_state=inter_state)
        prepared.append(
            _PreparedLine(
                product_id=product.id,
                batch_id=batch.id,
                product_name=product.name,
                batch_no=batch.batch_no,
                expiry_date=batch.expiry_date,
                schedule=product.schedule,
                hsn_code=product.hsn_code,
                quantity_base=line.quantity_base,
                mrp_paise=batch.mrp_paise,
                unit_price_paise=line.unit_price_paise,
                discount_paise=line.discount_paise,
                gst_rate_basis_points=rate,
                gross_paise=gross,
                taxable_paise=taxable,
                tax_paise=tax,
                cgst_paise=cgst,
                sgst_paise=sgst,
                igst_paise=igst,
                total_paise=net,
                batch_override_reason=override_reason,
            )
        )
    return prepared


def _sum_totals(prepared: list[_PreparedLine]) -> _Totals:
    return _Totals(
        gross_paise=sum(line.gross_paise for line in prepared),
        discount_paise=sum(line.discount_paise for line in prepared),
        taxable_paise=sum(line.taxable_paise for line in prepared),
        tax_paise=sum(line.tax_paise for line in prepared),
        cgst_paise=sum(line.cgst_paise for line in prepared),
        sgst_paise=sum(line.sgst_paise for line in prepared),
        igst_paise=sum(line.igst_paise for line in prepared),
        total_paise=sum(line.total_paise for line in prepared),
    )


def _apply_totals(invoice: SaleInvoice, totals: _Totals) -> None:
    invoice.gross_paise = totals.gross_paise
    invoice.discount_paise = totals.discount_paise
    invoice.taxable_paise = totals.taxable_paise
    invoice.tax_paise = totals.tax_paise
    invoice.cgst_paise = totals.cgst_paise
    invoice.sgst_paise = totals.sgst_paise
    invoice.igst_paise = totals.igst_paise
    invoice.total_paise = totals.total_paise


def _insert_lines(
    session: Session, invoice: SaleInvoice, prepared: list[_PreparedLine]
) -> list[SaleInvoiceLine]:
    rows: list[SaleInvoiceLine] = []
    for position, item in enumerate(prepared, start=1):
        row = SaleInvoiceLine(
            invoice_id=invoice.id,
            position=position,
            product_id=item.product_id,
            batch_id=item.batch_id,
            product_name=item.product_name,
            batch_no=item.batch_no,
            expiry_date=item.expiry_date,
            schedule=item.schedule,
            hsn_code=item.hsn_code,
            quantity_base=item.quantity_base,
            mrp_paise=item.mrp_paise,
            unit_price_paise=item.unit_price_paise,
            discount_paise=item.discount_paise,
            gst_rate_basis_points=item.gst_rate_basis_points,
            gross_paise=item.gross_paise,
            taxable_paise=item.taxable_paise,
            tax_paise=item.tax_paise,
            cgst_paise=item.cgst_paise,
            sgst_paise=item.sgst_paise,
            igst_paise=item.igst_paise,
            total_paise=item.total_paise,
            batch_override_reason=item.batch_override_reason,
        )
        session.add(row)
        rows.append(row)
    session.flush()
    return rows


def _replace_lines(
    session: Session, invoice: SaleInvoice, prepared: list[_PreparedLine]
) -> list[SaleInvoiceLine]:
    existing = session.scalars(
        select(SaleInvoiceLine).where(SaleInvoiceLine.invoice_id == invoice.id)
    ).all()
    for row in existing:
        session.delete(row)
    session.flush()
    return _insert_lines(session, invoice, prepared)


def _get_invoice(session: Session, invoice_id: uuid.UUID) -> SaleInvoice:
    invoice = session.get(SaleInvoice, invoice_id)
    if invoice is None:
        raise NotFoundError("Sale invoice not found.")
    return invoice


def _get_held_bill(session: Session, bill_id: uuid.UUID) -> SaleInvoice:
    invoice = _get_invoice(session, bill_id)
    if invoice.status != "held":
        raise InvalidInputError("Finalised invoices cannot be changed.")
    return invoice


def _check_request_key_unused(session: Session, request_key: str) -> SaleInvoice | None:
    return session.scalar(select(SaleInvoice).where(SaleInvoice.request_key == request_key))


# --- Held bills --------------------------------------------------------------


def create_held_bill(
    session: Session, draft: BillDraft, *, request_key: str, actor: Actor | None = None
) -> SaleInvoice:
    """Save a draft bill. Same request key returns the same bill, not a new one."""
    cleaned_key = _validate_request_key(request_key)
    text = _clean_draft(draft)
    with immediate_transaction(session):
        existing = _check_request_key_unused(session, cleaned_key)
        if existing is not None:
            return existing
        inter_state = _is_inter_state(session, text.customer_state)
        prepared = _prepare_lines(session, draft, inter_state=inter_state)
        customer_id = _resolve_customer(session, draft.customer_id)
        invoice = SaleInvoice(
            request_key=cleaned_key,
            status="held",
            customer_id=customer_id,
            sale_date=draft.sale_date,
            created_by=actor.user_id if actor is not None else None,
        )
        _apply_text(invoice, text, inter_state=inter_state)
        _apply_totals(invoice, _sum_totals(prepared))
        session.add(invoice)
        session.flush()
        _insert_lines(session, invoice, prepared)
        append_audit_entry(
            session,
            action=ACTION_BILL_HELD,
            actor=actor,
            entity_type="sale_invoice",
            entity_id=str(invoice.id),
            summary="Held a bill",
            detail={"lines": len(prepared), "total_paise": invoice.total_paise},
        )
    return invoice


def update_held_bill(
    session: Session,
    bill_id: uuid.UUID,
    draft: BillDraft,
    *,
    actor: Actor | None = None,
) -> SaleInvoice:
    text = _clean_draft(draft)
    with immediate_transaction(session):
        invoice = _get_held_bill(session, bill_id)
        inter_state = _is_inter_state(session, text.customer_state)
        prepared = _prepare_lines(session, draft, inter_state=inter_state)
        invoice.customer_id = _resolve_customer(session, draft.customer_id)
        invoice.sale_date = draft.sale_date
        _apply_text(invoice, text, inter_state=inter_state)
        _apply_totals(invoice, _sum_totals(prepared))
        _replace_lines(session, invoice, prepared)
        invoice.updated_at = utc_now()
        append_audit_entry(
            session,
            action=ACTION_BILL_HELD_UPDATED,
            actor=actor,
            entity_type="sale_invoice",
            entity_id=str(invoice.id),
            summary="Updated a held bill",
            detail={"lines": len(prepared), "total_paise": invoice.total_paise},
        )
    return invoice


def discard_held_bill(session: Session, bill_id: uuid.UUID, *, actor: Actor | None = None) -> None:
    with immediate_transaction(session):
        invoice = _get_held_bill(session, bill_id)
        append_audit_entry(
            session,
            action=ACTION_BILL_DISCARDED,
            actor=actor,
            entity_type="sale_invoice",
            entity_id=str(invoice.id),
            summary="Discarded a held bill",
            detail={"total_paise": invoice.total_paise},
        )
        session.delete(invoice)
        session.flush()


def list_held_bills(session: Session) -> list[SaleInvoice]:
    stmt = (
        select(SaleInvoice)
        .where(SaleInvoice.status == "held")
        .order_by(SaleInvoice.updated_at.desc(), SaleInvoice.id.desc())
    )
    return list(session.scalars(stmt).all())


# --- Finalisation ------------------------------------------------------------


def _validate_payments(payments: list[PaymentInput]) -> list[tuple[str, int, str | None]]:
    cleaned: list[tuple[str, int, str | None]] = []
    for payment in payments:
        _check_whole(payment.amount_paise, "Payment amount", minimum=1)
        mode = payment.mode.strip().lower()
        if mode not in PAYMENT_MODES:
            raise InvalidInputError("Payment mode must be cash, card, upi, bank, cheque or other.")
        reference = _clean_optional(payment.reference, "Payment reference", 60)
        cleaned.append((mode, payment.amount_paise, reference))
    return cleaned


def _check_supervisor(
    session: Session, supervisor: SupervisorCredentials | None, actor: Actor | None
) -> User:
    if supervisor is None:
        raise InvalidInputError("A pharmacist must approve this scheduled sale.")
    username = supervisor.username.strip().lower()
    user = session.scalar(select(User).where(User.username == username))
    if user is None or not user.is_active:
        raise InvalidInputError("Supervisor sign-in failed.")
    if actor is not None and user.id == actor.user_id:
        raise InvalidInputError("Supervisor must be another user.")
    if not verify_password(user.password_hash, supervisor.password):
        raise InvalidInputError("Supervisor sign-in failed.")
    codes = session.scalars(
        select(RolePermission.permission_code).where(RolePermission.role_id == user.role_id)
    ).all()
    if PERM_SELL_SCHEDULED not in set(codes):
        raise InvalidInputError("Supervisor cannot approve scheduled sales.")
    return user


def _finalise_invoice(
    session: Session,
    invoice: SaleInvoice,
    lines: list[SaleInvoiceLine],
    payments: list[PaymentInput],
    *,
    actor: Actor | None,
    role_name: str,
    permissions: frozenset[str],
    supervisor: SupervisorCredentials | None,
) -> None:
    schedules = {line.schedule for line in lines if line.schedule in SCHEDULED}
    supervisor_user: User | None = None
    if schedules:
        if PERM_SELL_SCHEDULED not in permissions:
            raise PermissionDeniedError("You do not have permission to sell scheduled drugs.")
        if not invoice.prescriber_name or not invoice.prescriber_reg_no:
            raise InvalidInputError(
                "Scheduled drugs need the prescriber name and registration number."
            )
        if ("H1" in schedules or "X" in schedules) and not invoice.customer_name:
            raise InvalidInputError("Schedule H1 and X drugs need the patient name.")
        if role_name == "Cashier":
            supervisor_user = _check_supervisor(session, supervisor, actor)
    limit = discount_limit_basis_points(role_name, permissions)
    if (
        invoice.discount_paise > 0
        and limit is not None
        and invoice.discount_paise * 10000 > invoice.gross_paise * limit
    ):
        raise InvalidInputError(f"Discount is above the limit of {limit / 100:g}% for this role.")
    cleaned_payments = _validate_payments(payments)
    paid_total = sum(amount for _mode, amount, _ref in cleaned_payments)
    if paid_total > invoice.total_paise:
        raise InvalidInputError("Payments are more than the bill total.")
    credit_amount = invoice.total_paise - paid_total
    credit_customer: Customer | None = None
    if credit_amount > 0:
        if invoice.customer_id is None:
            raise InvalidInputError(
                "Payments must add up to the bill total. Choose a customer for a credit sale."
            )
        credit_customer = session.get(Customer, invoice.customer_id)
        if credit_customer is None:
            raise NotFoundError("Customer not found.")
        if not credit_customer.is_active:
            raise InvalidInputError("Customer is not active.")
        balance = customer_balance(session, credit_customer.id)
        if balance + credit_amount > credit_customer.credit_limit_paise:
            left = max(credit_customer.credit_limit_paise - balance, 0)
            raise InvalidInputError(
                f"Credit sale is more than the credit left for {credit_customer.name}. "
                f"Credit left: {left} paise."
            )
    invoice_no = take_next_number(session, SALES_DOC_TYPE, on_date=invoice.sale_date)
    invoice.financial_year = current_financial_year(invoice.sale_date)
    invoice.invoice_no = invoice_no
    for line in lines:
        batch = session.get(Batch, line.batch_id)
        if batch is None:
            raise NotFoundError("Batch not found.")
        record_movement(
            session,
            batch=batch,
            movement_type="sale",
            quantity_delta=-line.quantity_base,
            reference_type="sale_invoice",
            reference_id=str(invoice.id),
            reason=f"Sale {invoice_no}",
            actor=actor,
        )
    for position, (mode, amount_paise, reference) in enumerate(cleaned_payments, start=1):
        session.add(
            SalePayment(
                invoice_id=invoice.id,
                position=position,
                mode=mode,
                amount_paise=amount_paise,
                reference=reference,
            )
        )
    if credit_amount > 0 and credit_customer is not None:
        post_credit_entry(
            session,
            customer_id=credit_customer.id,
            entry_type=ENTRY_SALE,
            entry_date=invoice.sale_date,
            amount_paise=credit_amount,
            reference_type="sale_invoice",
            reference_id=str(invoice.id),
            note=f"Invoice {invoice_no}",
            actor=actor,
        )
    invoice.paid_paise = paid_total
    invoice.status = "finalised"
    invoice.finalised_at = utc_now()
    invoice.finalised_by = actor.user_id if actor is not None else None
    invoice.updated_at = utc_now()
    if supervisor_user is not None:
        invoice.supervisor_user_id = supervisor_user.id
        invoice.supervisor_username = supervisor_user.username
    session.flush()
    append_audit_entry(
        session,
        action=ACTION_SALE_FINALISED,
        actor=actor,
        entity_type="sale_invoice",
        entity_id=str(invoice.id),
        summary=f"Finalised invoice {invoice_no}",
        detail={
            "total_paise": invoice.total_paise,
            "credit_paise": credit_amount,
            "lines": len(lines),
            "payment_modes": sorted({mode for mode, _amount, _ref in cleaned_payments}),
            "supervisor": supervisor_user.username if supervisor_user is not None else None,
        },
    )


def create_and_finalise_bill(
    session: Session,
    draft: BillDraft,
    *,
    request_key: str,
    payments: list[PaymentInput],
    actor: Actor | None = None,
    role_name: str,
    permissions: frozenset[str],
    supervisor: SupervisorCredentials | None = None,
) -> SaleInvoice:
    """Save and finalise a bill in one transaction. Same request key is a replay."""
    cleaned_key = _validate_request_key(request_key)
    text = _clean_draft(draft)
    with immediate_transaction(session):
        existing = _check_request_key_unused(session, cleaned_key)
        if existing is not None:
            return existing
        inter_state = _is_inter_state(session, text.customer_state)
        prepared = _prepare_lines(session, draft, inter_state=inter_state)
        customer_id = _resolve_customer(session, draft.customer_id)
        invoice = SaleInvoice(
            request_key=cleaned_key,
            status="held",
            customer_id=customer_id,
            sale_date=draft.sale_date,
            created_by=actor.user_id if actor is not None else None,
        )
        _apply_text(invoice, text, inter_state=inter_state)
        _apply_totals(invoice, _sum_totals(prepared))
        session.add(invoice)
        session.flush()
        lines = _insert_lines(session, invoice, prepared)
        _finalise_invoice(
            session,
            invoice,
            lines,
            payments,
            actor=actor,
            role_name=role_name,
            permissions=permissions,
            supervisor=supervisor,
        )
    return invoice


def finalise_bill(
    session: Session,
    bill_id: uuid.UUID,
    *,
    payments: list[PaymentInput],
    actor: Actor | None = None,
    role_name: str,
    permissions: frozenset[str],
    supervisor: SupervisorCredentials | None = None,
) -> SaleInvoice:
    """Finalise a held bill. A second call returns the same finalised invoice."""
    with immediate_transaction(session):
        invoice = _get_invoice(session, bill_id)
        if invoice.status == "finalised":
            return invoice
        lines = sale_invoice_lines(session, invoice.id)
        _finalise_invoice(
            session,
            invoice,
            lines,
            payments,
            actor=actor,
            role_name=role_name,
            permissions=permissions,
            supervisor=supervisor,
        )
    return invoice


# --- Reads -------------------------------------------------------------------


def list_sale_invoices(
    session: Session,
    *,
    from_date: date | None = None,
    to_date: date | None = None,
) -> list[SaleInvoice]:
    stmt = (
        select(SaleInvoice)
        .where(SaleInvoice.status == "finalised")
        .order_by(SaleInvoice.sale_date.desc(), SaleInvoice.finalised_at.desc())
    )
    if from_date is not None:
        stmt = stmt.where(SaleInvoice.sale_date >= from_date)
    if to_date is not None:
        stmt = stmt.where(SaleInvoice.sale_date <= to_date)
    return list(session.scalars(stmt).all())


def get_sale_invoice(session: Session, invoice_id: uuid.UUID) -> SaleInvoice:
    return _get_invoice(session, invoice_id)


def sale_invoice_lines(session: Session, invoice_id: uuid.UUID) -> list[SaleInvoiceLine]:
    stmt = (
        select(SaleInvoiceLine)
        .where(SaleInvoiceLine.invoice_id == invoice_id)
        .order_by(SaleInvoiceLine.position, SaleInvoiceLine.id)
    )
    return list(session.scalars(stmt).all())


def sale_invoice_payments(session: Session, invoice_id: uuid.UUID) -> list[SalePayment]:
    stmt = (
        select(SalePayment)
        .where(SalePayment.invoice_id == invoice_id)
        .order_by(SalePayment.position, SalePayment.id)
    )
    return list(session.scalars(stmt).all())


def h1_register(
    session: Session,
    *,
    from_date: date | None = None,
    to_date: date | None = None,
) -> list[H1RegisterRow]:
    """Rows for the Schedule H1 register: sold H1 items with patient and prescriber."""
    stmt = (
        select(SaleInvoiceLine, SaleInvoice)
        .join(SaleInvoice, SaleInvoiceLine.invoice_id == SaleInvoice.id)
        .where(
            SaleInvoice.status == "finalised",
            SaleInvoiceLine.schedule == "H1",
        )
        .order_by(SaleInvoice.sale_date, SaleInvoice.id, SaleInvoiceLine.id)
    )
    if from_date is not None:
        stmt = stmt.where(SaleInvoice.sale_date >= from_date)
    if to_date is not None:
        stmt = stmt.where(SaleInvoice.sale_date <= to_date)
    rows: list[H1RegisterRow] = []
    for line, invoice in session.execute(stmt).all():
        rows.append(
            H1RegisterRow(
                invoice_id=invoice.id,
                invoice_no=invoice.invoice_no or "",
                sale_date=invoice.sale_date,
                product_name=line.product_name,
                batch_no=line.batch_no,
                expiry_date=line.expiry_date,
                quantity_base=line.quantity_base,
                patient_name=invoice.customer_name,
                prescriber_name=invoice.prescriber_name,
                prescriber_reg_no=invoice.prescriber_reg_no,
            )
        )
    return rows
