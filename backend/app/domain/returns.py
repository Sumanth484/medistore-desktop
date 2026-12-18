"""Sales returns and credit notes.

A return points at lines of one finalised sale invoice. Each line can return
up to the quantity still unsold on that invoice line. The refund amount uses
the original line tax rate and tax split (CGST/SGST or IGST). A returned item
adds stock back to its batch only when it is fit for sale. Goods that are not
fit for sale stay off sellable stock and are marked as not restocked.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import date

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.audit.service import ACTION_SALE_RETURNED, Actor, append_audit_entry
from app.db.models import Batch, SaleInvoice, SaleInvoiceLine, SaleReturn, SaleReturnLine
from app.db.transaction import immediate_transaction
from app.domain.billing import PAYMENT_MODES
from app.domain.credit import ENTRY_RETURN, post_credit_entry
from app.domain.errors import InvalidInputError, NotFoundError
from app.domain.number_series import current_financial_year, take_next_number
from app.domain.stock import record_movement

CREDIT_NOTE_DOC_TYPE = "credit_note"
REFUND_MODES = PAYMENT_MODES | {"credit"}


@dataclass(frozen=True)
class ReturnLineInput:
    invoice_line_id: uuid.UUID
    quantity_base: int
    restock: bool = True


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


def _returned_quantity(session: Session, invoice_line_id: uuid.UUID) -> int:
    total = session.scalar(
        select(func.coalesce(func.sum(SaleReturnLine.quantity_base), 0)).where(
            SaleReturnLine.invoice_line_id == invoice_line_id
        )
    )
    return int(total or 0)


def _returned_total(session: Session, invoice_line_id: uuid.UUID) -> int:
    total = session.scalar(
        select(func.coalesce(func.sum(SaleReturnLine.total_paise), 0)).where(
            SaleReturnLine.invoice_line_id == invoice_line_id
        )
    )
    return int(total or 0)


def _returned_taxable(session: Session, invoice_line_id: uuid.UUID) -> int:
    total = session.scalar(
        select(func.coalesce(func.sum(SaleReturnLine.taxable_paise), 0)).where(
            SaleReturnLine.invoice_line_id == invoice_line_id
        )
    )
    return int(total or 0)


def _split_tax(tax_paise: int, *, inter_state: bool) -> tuple[int, int, int]:
    if inter_state:
        return 0, 0, tax_paise
    cgst = tax_paise // 2
    return cgst, tax_paise - cgst, 0


def _get_return(session: Session, return_id: uuid.UUID) -> SaleReturn:
    found = session.get(SaleReturn, return_id)
    if found is None:
        raise NotFoundError("Credit note not found.")
    return found


def post_sale_return(
    session: Session,
    *,
    request_key: str,
    invoice_id: uuid.UUID,
    return_date: date,
    reason: str,
    refund_mode: str,
    refund_reference: str | None = None,
    lines: list[ReturnLineInput],
    actor: Actor | None = None,
) -> SaleReturn:
    """Post a credit note for a finalised sale invoice in one transaction."""
    cleaned_key = _clean_text(request_key, "Request key", 64)
    cleaned_reason = _clean_text(reason, "Return reason", 200)
    cleaned_mode = refund_mode.strip().lower()
    if cleaned_mode not in REFUND_MODES:
        raise InvalidInputError(
            "Refund mode must be cash, card, upi, bank, cheque, other or credit."
        )
    cleaned_reference = _clean_optional(refund_reference, "Refund reference", 60)
    if not lines:
        raise InvalidInputError("Return needs at least one line.")
    with immediate_transaction(session):
        existing = session.scalar(select(SaleReturn).where(SaleReturn.request_key == cleaned_key))
        if existing is not None:
            return existing
        invoice = session.get(SaleInvoice, invoice_id)
        if invoice is None:
            raise NotFoundError("Sale invoice not found.")
        if invoice.status != "finalised":
            raise InvalidInputError("Only finalised invoices can be returned.")
        if return_date < invoice.sale_date:
            raise InvalidInputError("Return date cannot be before the sale date.")
        credit_note_no = take_next_number(session, CREDIT_NOTE_DOC_TYPE, on_date=return_date)
        sale_return = SaleReturn(
            credit_note_no=credit_note_no,
            financial_year=current_financial_year(return_date),
            request_key=cleaned_key,
            invoice_id=invoice.id,
            return_date=return_date,
            reason=cleaned_reason,
            refund_mode=cleaned_mode,
            refund_reference=cleaned_reference,
            created_by=actor.user_id if actor is not None else None,
        )
        session.add(sale_return)
        session.flush()
        sums = [0, 0, 0, 0, 0, 0]
        for position, line in enumerate(lines, start=1):
            invoice_line = session.get(SaleInvoiceLine, line.invoice_line_id)
            if invoice_line is None or invoice_line.invoice_id != invoice.id:
                raise InvalidInputError("Return line must belong to this invoice.")
            _check_whole(line.quantity_base, "Return quantity", minimum=1)
            already_qty = _returned_quantity(session, invoice_line.id)
            remaining_qty = invoice_line.quantity_base - already_qty
            if line.quantity_base > remaining_qty:
                raise InvalidInputError(
                    "Return quantity is more than the quantity left on this invoice line."
                )
            if line.quantity_base == remaining_qty:
                line_total = invoice_line.total_paise - _returned_total(session, invoice_line.id)
                line_taxable = invoice_line.taxable_paise - _returned_taxable(
                    session, invoice_line.id
                )
            else:
                line_total = (
                    invoice_line.total_paise * line.quantity_base + invoice_line.quantity_base // 2
                ) // invoice_line.quantity_base
                line_taxable = (
                    invoice_line.taxable_paise * line.quantity_base
                    + invoice_line.quantity_base // 2
                ) // invoice_line.quantity_base
            line_tax = line_total - line_taxable
            cgst, sgst, igst = _split_tax(line_tax, inter_state=invoice.inter_state)
            batch = session.get(Batch, invoice_line.batch_id)
            if batch is None:
                raise NotFoundError("Batch not found.")
            if line.restock:
                record_movement(
                    session,
                    batch=batch,
                    movement_type="sale_return",
                    quantity_delta=line.quantity_base,
                    reference_type="sale_return",
                    reference_id=str(sale_return.id),
                    reason=f"Credit note {credit_note_no}",
                    actor=actor,
                )
            session.add(
                SaleReturnLine(
                    return_id=sale_return.id,
                    position=position,
                    invoice_line_id=invoice_line.id,
                    product_id=invoice_line.product_id,
                    batch_id=invoice_line.batch_id,
                    quantity_base=line.quantity_base,
                    restock=line.restock,
                    gst_rate_basis_points=invoice_line.gst_rate_basis_points,
                    taxable_paise=line_taxable,
                    tax_paise=line_tax,
                    cgst_paise=cgst,
                    sgst_paise=sgst,
                    igst_paise=igst,
                    total_paise=line_total,
                )
            )
            session.flush()
            sums[0] += line_taxable
            sums[1] += line_tax
            sums[2] += cgst
            sums[3] += sgst
            sums[4] += igst
            sums[5] += line_total
        sale_return.taxable_paise = sums[0]
        sale_return.tax_paise = sums[1]
        sale_return.cgst_paise = sums[2]
        sale_return.sgst_paise = sums[3]
        sale_return.igst_paise = sums[4]
        sale_return.total_paise = sums[5]
        session.flush()
        if cleaned_mode == "credit" and sale_return.total_paise > 0:
            if invoice.customer_id is None:
                raise InvalidInputError("A credit refund needs a sale to a customer.")
            post_credit_entry(
                session,
                customer_id=invoice.customer_id,
                entry_type=ENTRY_RETURN,
                entry_date=return_date,
                amount_paise=-sale_return.total_paise,
                reference_type="sale_return",
                reference_id=str(sale_return.id),
                note=f"Credit note {credit_note_no}",
                actor=actor,
            )
        append_audit_entry(
            session,
            action=ACTION_SALE_RETURNED,
            actor=actor,
            entity_type="sale_return",
            entity_id=str(sale_return.id),
            summary=f"Posted credit note {credit_note_no} for invoice {invoice.invoice_no}",
            detail={
                "invoice_id": str(invoice.id),
                "total_paise": sale_return.total_paise,
                "lines": len(lines),
                "restocked": any(line.restock for line in lines),
                "refund_mode": cleaned_mode,
            },
        )
    return sale_return


def list_sale_returns(
    session: Session,
    *,
    invoice_id: uuid.UUID | None = None,
    from_date: date | None = None,
    to_date: date | None = None,
) -> list[SaleReturn]:
    stmt = select(SaleReturn).order_by(SaleReturn.return_date.desc(), SaleReturn.id.desc())
    if invoice_id is not None:
        stmt = stmt.where(SaleReturn.invoice_id == invoice_id)
    if from_date is not None:
        stmt = stmt.where(SaleReturn.return_date >= from_date)
    if to_date is not None:
        stmt = stmt.where(SaleReturn.return_date <= to_date)
    return list(session.scalars(stmt).all())


def get_sale_return(session: Session, return_id: uuid.UUID) -> SaleReturn:
    return _get_return(session, return_id)


def sale_return_lines(session: Session, return_id: uuid.UUID) -> list[SaleReturnLine]:
    stmt = (
        select(SaleReturnLine)
        .where(SaleReturnLine.return_id == return_id)
        .order_by(SaleReturnLine.position, SaleReturnLine.id)
    )
    return list(session.scalars(stmt).all())
