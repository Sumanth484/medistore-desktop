"""Purchases: suppliers, purchase invoices, payments, returns and dues.

A purchase invoice posts in one transaction. Each line adds stock to a batch
through the stock ledger, including free quantity. Free units share the line
cost, so the batch effective cost per base unit is lower. Payments and
purchase returns (debit notes) reduce what the shop owes a supplier.
"""

from __future__ import annotations

import re
import uuid
from dataclasses import dataclass
from datetime import date

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.audit.service import (
    ACTION_PURCHASE_POSTED,
    ACTION_PURCHASE_RETURN_POSTED,
    ACTION_SUPPLIER_CREATED,
    ACTION_SUPPLIER_PAYMENT_RECORDED,
    ACTION_SUPPLIER_UPDATED,
    Actor,
    append_audit_entry,
)
from app.common.clock import utc_now
from app.db.models import (
    Batch,
    Product,
    PurchaseInvoice,
    PurchaseInvoiceLine,
    PurchaseReturn,
    PurchaseReturnLine,
    Supplier,
    SupplierPayment,
)
from app.db.transaction import immediate_transaction
from app.domain.errors import InvalidInputError, NotFoundError
from app.domain.number_series import take_next_number
from app.domain.stock import record_movement

PHONE_PATTERN = re.compile(r"^[0-9+\-\s()]{3,30}$")
GSTIN_PATTERN = re.compile(r"^[0-9A-Z]{15}$")
PAYMENT_MODES = frozenset({"cash", "bank", "upi", "cheque", "other"})
GST_MAX_BASIS_POINTS = 10000


@dataclass(frozen=True)
class PurchaseLineInput:
    product_id: uuid.UUID
    batch_no: str
    expiry_date: date
    mrp_paise: int
    quantity_base: int
    purchase_rate_paise: int
    gst_rate_basis_points: int
    free_qty_base: int = 0


@dataclass(frozen=True)
class ReturnLineInput:
    invoice_line_id: uuid.UUID
    quantity_base: int


@dataclass(frozen=True)
class SupplierAgeing:
    supplier_id: uuid.UUID
    supplier_name: str
    outstanding_paise: int
    current_paise: int
    days_31_60_paise: int
    days_61_90_paise: int
    over_90_paise: int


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


def _check_whole(value: int, label: str, *, minimum: int, maximum: int | None = None) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise InvalidInputError(f"{label} must be a whole number.")
    if value < minimum:
        raise InvalidInputError(f"{label} must be {minimum} or more.")
    if maximum is not None and value > maximum:
        raise InvalidInputError(f"{label} must be {maximum} or less.")
    return value


def _gst_tax(line_total_paise: int, rate_basis_points: int) -> int:
    """Round tax to the nearest paisa, half up."""
    return (line_total_paise * rate_basis_points + 5000) // 10000


def _get_supplier(session: Session, supplier_id: uuid.UUID) -> Supplier:
    supplier = session.get(Supplier, supplier_id)
    if supplier is None:
        raise NotFoundError("Supplier not found.")
    return supplier


def _get_invoice(session: Session, invoice_id: uuid.UUID) -> PurchaseInvoice:
    invoice = session.get(PurchaseInvoice, invoice_id)
    if invoice is None:
        raise NotFoundError("Purchase invoice not found.")
    return invoice


# --- Suppliers ---------------------------------------------------------------


def list_suppliers(
    session: Session, *, search: str | None = None, include_inactive: bool = False
) -> list[Supplier]:
    stmt = select(Supplier).order_by(Supplier.name)
    if not include_inactive:
        stmt = stmt.where(Supplier.is_active.is_(True))
    if search is not None and search.strip():
        term = f"%{search.strip().lower()}%"
        stmt = stmt.where(
            func.lower(Supplier.name).like(term)
            | func.lower(func.coalesce(Supplier.phone, "")).like(term)
        )
    return list(session.scalars(stmt).all())


def get_supplier(session: Session, supplier_id: uuid.UUID) -> Supplier:
    return _get_supplier(session, supplier_id)


def _validate_gstin(value: str | None) -> str | None:
    cleaned = _clean_optional(value, "GSTIN", 15)
    if cleaned is None:
        return None
    upper = cleaned.upper()
    if GSTIN_PATTERN.fullmatch(upper) is None:
        raise InvalidInputError("GSTIN must have 15 letters or digits.")
    return upper


def _validate_phone(value: str | None) -> str | None:
    cleaned = _clean_optional(value, "Phone", 30)
    if cleaned is None:
        return None
    if PHONE_PATTERN.fullmatch(cleaned) is None:
        raise InvalidInputError("Phone has an unsupported character.")
    return cleaned


def create_supplier(
    session: Session,
    *,
    name: str,
    phone: str | None = None,
    gstin: str | None = None,
    address: str | None = None,
    actor: Actor | None = None,
) -> Supplier:
    cleaned_name = _clean_text(name, "Supplier name", 120)
    cleaned_phone = _validate_phone(phone)
    cleaned_gstin = _validate_gstin(gstin)
    cleaned_address = _clean_optional(address, "Address", 300)
    with immediate_transaction(session):
        duplicate = session.scalar(
            select(Supplier).where(func.lower(Supplier.name) == cleaned_name.lower())
        )
        if duplicate is not None:
            raise InvalidInputError("Supplier already exists.")
        supplier = Supplier(
            name=cleaned_name,
            phone=cleaned_phone,
            gstin=cleaned_gstin,
            address=cleaned_address,
            is_active=True,
        )
        session.add(supplier)
        session.flush()
        append_audit_entry(
            session,
            action=ACTION_SUPPLIER_CREATED,
            actor=actor,
            entity_type="supplier",
            entity_id=str(supplier.id),
            summary=f"Created supplier {cleaned_name}",
        )
    return supplier


def update_supplier(
    session: Session,
    supplier_id: uuid.UUID,
    *,
    name: str | None = None,
    phone: str | None = None,
    clear_phone: bool = False,
    gstin: str | None = None,
    clear_gstin: bool = False,
    address: str | None = None,
    clear_address: bool = False,
    is_active: bool | None = None,
    actor: Actor | None = None,
) -> Supplier:
    with immediate_transaction(session):
        supplier = _get_supplier(session, supplier_id)
        changes: list[str] = []
        if name is not None:
            cleaned_name = _clean_text(name, "Supplier name", 120)
            duplicate = session.scalar(
                select(Supplier).where(
                    func.lower(Supplier.name) == cleaned_name.lower(),
                    Supplier.id != supplier.id,
                )
            )
            if duplicate is not None:
                raise InvalidInputError("Supplier already exists.")
            if cleaned_name != supplier.name:
                supplier.name = cleaned_name
                changes.append("name")
        new_phone = None if clear_phone else _validate_phone(phone)
        if (clear_phone or phone is not None) and new_phone != supplier.phone:
            supplier.phone = new_phone
            changes.append("phone")
        new_gstin = None if clear_gstin else _validate_gstin(gstin)
        if (clear_gstin or gstin is not None) and new_gstin != supplier.gstin:
            supplier.gstin = new_gstin
            changes.append("gstin")
        new_address = None if clear_address else _clean_optional(address, "Address", 300)
        if (clear_address or address is not None) and new_address != supplier.address:
            supplier.address = new_address
            changes.append("address")
        if is_active is not None and is_active != supplier.is_active:
            supplier.is_active = is_active
            changes.append("is_active")
        append_audit_entry(
            session,
            action=ACTION_SUPPLIER_UPDATED,
            actor=actor,
            entity_type="supplier",
            entity_id=str(supplier.id),
            summary=f"Updated supplier {supplier.name}",
            detail={"changed_fields": sorted(changes)},
        )
    return supplier


# --- Balances ----------------------------------------------------------------


def _invoiced_total(session: Session, supplier_id: uuid.UUID) -> int:
    total = session.scalar(
        select(func.coalesce(func.sum(PurchaseInvoice.total_paise), 0)).where(
            PurchaseInvoice.supplier_id == supplier_id
        )
    )
    return int(total or 0)


def _paid_total(session: Session, supplier_id: uuid.UUID) -> int:
    total = session.scalar(
        select(func.coalesce(func.sum(SupplierPayment.amount_paise), 0)).where(
            SupplierPayment.supplier_id == supplier_id
        )
    )
    return int(total or 0)


def _returned_total(session: Session, supplier_id: uuid.UUID) -> int:
    total = session.scalar(
        select(func.coalesce(func.sum(PurchaseReturn.total_paise), 0)).where(
            PurchaseReturn.supplier_id == supplier_id
        )
    )
    return int(total or 0)


def supplier_balance(session: Session, supplier_id: uuid.UUID) -> int:
    """Amount the shop owes the supplier: invoices minus payments and returns."""
    return (
        _invoiced_total(session, supplier_id)
        - _paid_total(session, supplier_id)
        - _returned_total(session, supplier_id)
    )


# --- Purchase invoices -------------------------------------------------------


def list_purchase_invoices(
    session: Session,
    *,
    supplier_id: uuid.UUID | None = None,
    from_date: date | None = None,
    to_date: date | None = None,
) -> list[PurchaseInvoice]:
    stmt = select(PurchaseInvoice).order_by(
        PurchaseInvoice.invoice_date.desc(), PurchaseInvoice.id.desc()
    )
    if supplier_id is not None:
        stmt = stmt.where(PurchaseInvoice.supplier_id == supplier_id)
    if from_date is not None:
        stmt = stmt.where(PurchaseInvoice.invoice_date >= from_date)
    if to_date is not None:
        stmt = stmt.where(PurchaseInvoice.invoice_date <= to_date)
    return list(session.scalars(stmt).all())


def get_purchase_invoice(session: Session, invoice_id: uuid.UUID) -> PurchaseInvoice:
    return _get_invoice(session, invoice_id)


def invoice_lines(session: Session, invoice_id: uuid.UUID) -> list[PurchaseInvoiceLine]:
    stmt = (
        select(PurchaseInvoiceLine)
        .where(PurchaseInvoiceLine.invoice_id == invoice_id)
        .order_by(PurchaseInvoiceLine.id)
    )
    return list(session.scalars(stmt).all())


def post_purchase_invoice(
    session: Session,
    *,
    supplier_id: uuid.UUID,
    supplier_invoice_no: str,
    invoice_date: date,
    lines: list[PurchaseLineInput],
    actor: Actor | None = None,
) -> PurchaseInvoice:
    """Post a supplier invoice. Stock, batches and ledger rows change together."""
    cleaned_no = _clean_text(supplier_invoice_no, "Supplier invoice number", 60)
    if not lines:
        raise InvalidInputError("Purchase invoice needs at least one line.")
    with immediate_transaction(session):
        supplier = _get_supplier(session, supplier_id)
        duplicate = session.scalar(
            select(PurchaseInvoice).where(
                PurchaseInvoice.supplier_id == supplier.id,
                func.lower(PurchaseInvoice.supplier_invoice_no) == cleaned_no.lower(),
            )
        )
        if duplicate is not None:
            raise InvalidInputError("This supplier invoice is already posted.")
        invoice_no = take_next_number(session, "purchase_invoice", on_date=invoice_date)
        invoice = PurchaseInvoice(
            invoice_no=invoice_no,
            supplier_id=supplier.id,
            supplier_invoice_no=cleaned_no,
            invoice_date=invoice_date,
            subtotal_paise=0,
            tax_paise=0,
            total_paise=0,
            created_by=actor.user_id if actor is not None else None,
        )
        session.add(invoice)
        session.flush()
        subtotal = 0
        tax_total = 0
        for line in lines:
            product = session.get(Product, line.product_id)
            if product is None:
                raise NotFoundError("Product not found.")
            cleaned_batch_no = _clean_text(line.batch_no, "Batch number", 40)
            _check_whole(line.mrp_paise, "MRP", minimum=1)
            _check_whole(line.quantity_base, "Quantity", minimum=1)
            _check_whole(line.free_qty_base, "Free quantity", minimum=0)
            _check_whole(line.purchase_rate_paise, "Purchase rate", minimum=0)
            _check_whole(
                line.gst_rate_basis_points,
                "GST rate",
                minimum=0,
                maximum=GST_MAX_BASIS_POINTS,
            )
            line_total = line.quantity_base * line.purchase_rate_paise
            tax_amount = _gst_tax(line_total, line.gst_rate_basis_points)
            total = line_total + tax_amount
            total_units = line.quantity_base + line.free_qty_base
            effective_cost = (total + total_units // 2) // total_units
            batch = session.scalar(
                select(Batch).where(
                    Batch.product_id == product.id,
                    func.lower(Batch.batch_no) == cleaned_batch_no.lower(),
                    Batch.expiry_date == line.expiry_date,
                )
            )
            if batch is None:
                batch = Batch(
                    product_id=product.id,
                    batch_no=cleaned_batch_no,
                    expiry_date=line.expiry_date,
                    mrp_paise=line.mrp_paise,
                    purchase_rate_paise=effective_cost,
                    qty_on_hand=0,
                )
                session.add(batch)
                session.flush()
            else:
                batch.purchase_rate_paise = effective_cost
            record_movement(
                session,
                batch=batch,
                movement_type="purchase",
                quantity_delta=total_units,
                reference_type="purchase_invoice",
                reference_id=str(invoice.id),
                reason=f"Purchase {invoice_no}",
                actor=actor,
            )
            session.add(
                PurchaseInvoiceLine(
                    invoice_id=invoice.id,
                    product_id=product.id,
                    batch_id=batch.id,
                    batch_no=cleaned_batch_no,
                    expiry_date=line.expiry_date,
                    quantity_base=line.quantity_base,
                    free_qty_base=line.free_qty_base,
                    purchase_rate_paise=line.purchase_rate_paise,
                    gst_rate_basis_points=line.gst_rate_basis_points,
                    line_total_paise=line_total,
                    tax_amount_paise=tax_amount,
                    total_paise=total,
                    effective_cost_paise=effective_cost,
                )
            )
            subtotal += line_total
            tax_total += tax_amount
        invoice.subtotal_paise = subtotal
        invoice.tax_paise = tax_total
        invoice.total_paise = subtotal + tax_total
        session.flush()
        append_audit_entry(
            session,
            action=ACTION_PURCHASE_POSTED,
            actor=actor,
            entity_type="purchase_invoice",
            entity_id=str(invoice.id),
            summary=f"Posted purchase invoice {invoice_no} from {supplier.name}",
            detail={
                "supplier_id": str(supplier.id),
                "supplier_invoice_no": cleaned_no,
                "total_paise": invoice.total_paise,
                "lines": len(lines),
            },
        )
    return invoice


# --- Supplier payments -------------------------------------------------------


def record_supplier_payment(
    session: Session,
    *,
    supplier_id: uuid.UUID,
    amount_paise: int,
    paid_on: date,
    mode: str,
    reference: str | None = None,
    note: str | None = None,
    actor: Actor | None = None,
) -> SupplierPayment:
    _check_whole(amount_paise, "Payment amount", minimum=1)
    cleaned_mode = mode.strip().lower()
    if cleaned_mode not in PAYMENT_MODES:
        raise InvalidInputError("Payment mode must be cash, bank, upi, cheque or other.")
    cleaned_reference = _clean_optional(reference, "Payment reference", 60)
    cleaned_note = _clean_optional(note, "Payment note", 200)
    with immediate_transaction(session):
        supplier = _get_supplier(session, supplier_id)
        balance = supplier_balance(session, supplier.id)
        if amount_paise > balance:
            raise InvalidInputError(
                f"Payment is more than the supplier balance of {balance} paise."
            )
        payment = SupplierPayment(
            supplier_id=supplier.id,
            amount_paise=amount_paise,
            paid_on=paid_on,
            mode=cleaned_mode,
            reference=cleaned_reference,
            note=cleaned_note,
            created_by=actor.user_id if actor is not None else None,
        )
        session.add(payment)
        session.flush()
        append_audit_entry(
            session,
            action=ACTION_SUPPLIER_PAYMENT_RECORDED,
            actor=actor,
            entity_type="supplier_payment",
            entity_id=str(payment.id),
            summary=f"Paid {amount_paise} paise to {supplier.name}",
            detail={
                "supplier_id": str(supplier.id),
                "amount_paise": amount_paise,
                "mode": cleaned_mode,
            },
        )
    return payment


def list_supplier_payments(session: Session, supplier_id: uuid.UUID) -> list[SupplierPayment]:
    _get_supplier(session, supplier_id)
    stmt = (
        select(SupplierPayment)
        .where(SupplierPayment.supplier_id == supplier_id)
        .order_by(SupplierPayment.paid_on.desc(), SupplierPayment.id.desc())
    )
    return list(session.scalars(stmt).all())


# --- Purchase returns (debit notes) ------------------------------------------


def purchase_return_lines(session: Session, return_id: uuid.UUID) -> list[PurchaseReturnLine]:
    stmt = (
        select(PurchaseReturnLine)
        .where(PurchaseReturnLine.return_id == return_id)
        .order_by(PurchaseReturnLine.id)
    )
    return list(session.scalars(stmt).all())


def list_purchase_returns(
    session: Session, *, supplier_id: uuid.UUID | None = None
) -> list[PurchaseReturn]:
    stmt = select(PurchaseReturn).order_by(
        PurchaseReturn.return_date.desc(), PurchaseReturn.id.desc()
    )
    if supplier_id is not None:
        stmt = stmt.where(PurchaseReturn.supplier_id == supplier_id)
    return list(session.scalars(stmt).all())


def get_purchase_return(session: Session, return_id: uuid.UUID) -> PurchaseReturn:
    found = session.get(PurchaseReturn, return_id)
    if found is None:
        raise NotFoundError("Purchase return not found.")
    return found


def _returned_quantity(session: Session, invoice_line_id: uuid.UUID) -> int:
    total = session.scalar(
        select(func.coalesce(func.sum(PurchaseReturnLine.quantity_base), 0)).where(
            PurchaseReturnLine.invoice_line_id == invoice_line_id
        )
    )
    return int(total or 0)


def post_purchase_return(
    session: Session,
    *,
    invoice_id: uuid.UUID,
    return_date: date,
    reason: str,
    lines: list[ReturnLineInput],
    actor: Actor | None = None,
) -> PurchaseReturn:
    """Return goods to the supplier and reduce stock and payable in one transaction."""
    cleaned_reason = _clean_text(reason, "Return reason", 200)
    if not lines:
        raise InvalidInputError("Purchase return needs at least one line.")
    with immediate_transaction(session):
        invoice = _get_invoice(session, invoice_id)
        supplier = _get_supplier(session, invoice.supplier_id)
        debit_note_no = take_next_number(session, "debit_note", on_date=return_date)
        purchase_return = PurchaseReturn(
            debit_note_no=debit_note_no,
            supplier_id=supplier.id,
            invoice_id=invoice.id,
            return_date=return_date,
            total_paise=0,
            reason=cleaned_reason,
            created_by=actor.user_id if actor is not None else None,
        )
        session.add(purchase_return)
        session.flush()
        total_paise = 0
        for line in lines:
            invoice_line = session.get(PurchaseInvoiceLine, line.invoice_line_id)
            if invoice_line is None or invoice_line.invoice_id != invoice.id:
                raise InvalidInputError("Return line must belong to this purchase invoice.")
            _check_whole(line.quantity_base, "Return quantity", minimum=1)
            purchased = invoice_line.quantity_base + invoice_line.free_qty_base
            already = _returned_quantity(session, invoice_line.id)
            if already + line.quantity_base > purchased:
                raise InvalidInputError(
                    "Return quantity is more than the quantity left on this invoice line."
                )
            batch = session.get(Batch, invoice_line.batch_id)
            if batch is None:
                raise NotFoundError("Batch not found.")
            line_total = (
                invoice_line.total_paise * line.quantity_base + purchased // 2
            ) // purchased
            base_subtotal = (
                invoice_line.line_total_paise * line.quantity_base + purchased // 2
            ) // purchased
            tax_amount = line_total - base_subtotal
            record_movement(
                session,
                batch=batch,
                movement_type="purchase_return",
                quantity_delta=-line.quantity_base,
                reference_type="purchase_return",
                reference_id=str(purchase_return.id),
                reason=cleaned_reason,
                actor=actor,
            )
            session.add(
                PurchaseReturnLine(
                    return_id=purchase_return.id,
                    invoice_line_id=invoice_line.id,
                    product_id=invoice_line.product_id,
                    batch_id=invoice_line.batch_id,
                    quantity_base=line.quantity_base,
                    line_total_paise=base_subtotal,
                    tax_amount_paise=tax_amount,
                    total_paise=line_total,
                )
            )
            total_paise += line_total
        purchase_return.total_paise = total_paise
        session.flush()
        append_audit_entry(
            session,
            action=ACTION_PURCHASE_RETURN_POSTED,
            actor=actor,
            entity_type="purchase_return",
            entity_id=str(purchase_return.id),
            summary=f"Posted debit note {debit_note_no} to {supplier.name}",
            detail={
                "supplier_id": str(supplier.id),
                "invoice_id": str(invoice.id),
                "total_paise": total_paise,
                "lines": len(lines),
            },
        )
    return purchase_return


# --- Dues and ageing ---------------------------------------------------------


def supplier_ageing(session: Session, as_of: date | None = None) -> list[SupplierAgeing]:
    """Supplier dues split into age buckets. Credits reduce the oldest invoice first."""
    day = as_of or utc_now().date()
    suppliers = session.scalars(select(Supplier).order_by(Supplier.name)).all()
    result: list[SupplierAgeing] = []
    for supplier in suppliers:
        invoices = session.scalars(
            select(PurchaseInvoice)
            .where(PurchaseInvoice.supplier_id == supplier.id)
            .order_by(PurchaseInvoice.invoice_date, PurchaseInvoice.id)
        ).all()
        if not invoices:
            continue
        credits = _paid_total(session, supplier.id) + _returned_total(session, supplier.id)
        current = 0
        days_31_60 = 0
        days_61_90 = 0
        over_90 = 0
        for invoice in invoices:
            open_amount = invoice.total_paise
            if credits > 0:
                used = min(credits, open_amount)
                credits -= used
                open_amount -= used
            if open_amount <= 0:
                continue
            age = (day - invoice.invoice_date).days
            if age <= 30:
                current += open_amount
            elif age <= 60:
                days_31_60 += open_amount
            elif age <= 90:
                days_61_90 += open_amount
            else:
                over_90 += open_amount
        outstanding = current + days_31_60 + days_61_90 + over_90
        if outstanding > 0:
            result.append(
                SupplierAgeing(
                    supplier_id=supplier.id,
                    supplier_name=supplier.name,
                    outstanding_paise=outstanding,
                    current_paise=current,
                    days_31_60_paise=days_31_60,
                    days_61_90_paise=days_61_90,
                    over_90_paise=over_90,
                )
            )
    return result
