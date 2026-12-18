"""Stock batches and the append-only stock ledger.

Every batch keeps a cached quantity on hand (`qty_on_hand`). Each change to
that quantity also adds one `stock_ledger` row with the signed change and the
balance after it. Ledger rows are never edited or removed. A movement that
would make stock negative is rejected.
"""

from __future__ import annotations

import uuid
from datetime import date

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.audit.service import (
    ACTION_BATCH_CREATED,
    ACTION_BATCH_QUARANTINED,
    ACTION_BATCH_RELEASED,
    ACTION_BATCH_UPDATED,
    ACTION_STOCK_ADJUSTED,
    Actor,
    append_audit_entry,
)
from app.common.clock import utc_now
from app.db.models import Batch, Product, StockLedger
from app.db.transaction import immediate_transaction
from app.domain.errors import InvalidInputError, NotFoundError

MOVEMENT_IN = frozenset({"opening", "purchase", "sale_return", "adjustment_in"})
MOVEMENT_OUT = frozenset({"purchase_return", "sale", "adjustment_out", "expiry_writeoff", "damage"})
MOVEMENT_TYPES = MOVEMENT_IN | MOVEMENT_OUT
ADJUSTMENT_REASON_CODES = frozenset(
    {"damage", "expiry_writeoff", "theft", "count_correction", "other"}
)
ADJUSTMENT_APPROVAL_LIMIT_PAISE = 50000


def _clean_text(value: str, label: str, max_length: int) -> str:
    cleaned = value.strip()
    if not cleaned:
        raise InvalidInputError(f"{label} must not be empty.")
    if len(cleaned) > max_length:
        raise InvalidInputError(f"{label} must have {max_length} characters or fewer.")
    return cleaned


def _clean_optional_text(value: str | None, label: str, max_length: int) -> str | None:
    if value is None:
        return None
    cleaned = value.strip()
    if not cleaned:
        return None
    if len(cleaned) > max_length:
        raise InvalidInputError(f"{label} must have {max_length} characters or fewer.")
    return cleaned


def _validate_reason_code(reason_code: str) -> str:
    cleaned = reason_code.strip().lower()
    if cleaned not in ADJUSTMENT_REASON_CODES:
        raise InvalidInputError(
            "Adjustment reason code must be damage, expiry_writeoff, theft, "
            "count_correction or other."
        )
    return cleaned


def _check_whole_number(value: int, label: str, *, minimum: int) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise InvalidInputError(f"{label} must be a whole number.")
    if value < minimum:
        raise InvalidInputError(f"{label} must be {minimum} or more.")
    return value


def _get_product(session: Session, product_id: uuid.UUID) -> Product:
    product = session.get(Product, product_id)
    if product is None:
        raise NotFoundError("Product not found.")
    return product


def _get_batch(session: Session, batch_id: uuid.UUID) -> Batch:
    batch = session.get(Batch, batch_id)
    if batch is None:
        raise NotFoundError("Batch not found.")
    return batch


def list_batches(
    session: Session,
    *,
    product_id: uuid.UUID | None = None,
    search: str | None = None,
    in_stock_only: bool = False,
    rack: str | None = None,
) -> list[Batch]:
    stmt = select(Batch).order_by(Batch.expiry_date, Batch.batch_no, Batch.id)
    if product_id is not None:
        stmt = stmt.where(Batch.product_id == product_id)
    if in_stock_only:
        stmt = stmt.where(Batch.qty_on_hand > 0)
    if rack is not None and rack.strip():
        stmt = stmt.where(func.lower(Batch.rack) == rack.strip().lower())
    if search is not None and search.strip():
        stmt = stmt.where(func.lower(Batch.batch_no).like(f"%{search.strip().lower()}%"))
    return list(session.scalars(stmt).all())


def get_batch(session: Session, batch_id: uuid.UUID) -> Batch:
    return _get_batch(session, batch_id)


def list_ledger(
    session: Session,
    *,
    product_id: uuid.UUID | None = None,
    batch_id: uuid.UUID | None = None,
    limit: int = 100,
) -> list[StockLedger]:
    bounded = max(1, min(limit, 500))
    stmt = select(StockLedger).order_by(StockLedger.created_at.desc(), StockLedger.id.desc())
    if product_id is not None:
        stmt = stmt.where(StockLedger.product_id == product_id)
    if batch_id is not None:
        stmt = stmt.where(StockLedger.batch_id == batch_id)
    return list(session.scalars(stmt.limit(bounded)).all())


def record_movement(
    session: Session,
    *,
    batch: Batch,
    movement_type: str,
    quantity_delta: int,
    reference_type: str | None = None,
    reference_id: str | None = None,
    reason: str | None = None,
    actor: Actor | None = None,
) -> StockLedger:
    """Add one ledger row and update batch stock. Call inside a transaction."""
    if movement_type not in MOVEMENT_TYPES:
        raise InvalidInputError("Unknown stock movement type.")
    if isinstance(quantity_delta, bool) or not isinstance(quantity_delta, int):
        raise InvalidInputError("Quantity change must be a whole number.")
    if quantity_delta == 0:
        raise InvalidInputError("Quantity change must not be zero.")
    if movement_type in MOVEMENT_IN and quantity_delta < 0:
        raise InvalidInputError("This movement must add stock.")
    if movement_type in MOVEMENT_OUT and quantity_delta > 0:
        raise InvalidInputError("This movement must remove stock.")
    new_balance = batch.qty_on_hand + quantity_delta
    if new_balance < 0:
        raise InvalidInputError(
            f"Not enough stock in batch {batch.batch_no}. "
            f"On hand: {batch.qty_on_hand}, change: {quantity_delta}."
        )
    cleaned_reason = reason.strip() if reason is not None else ""
    if len(cleaned_reason) > 200:
        raise InvalidInputError("Reason must have 200 characters or fewer.")
    batch.qty_on_hand = new_balance
    entry = StockLedger(
        product_id=batch.product_id,
        batch_id=batch.id,
        movement_type=movement_type,
        quantity_delta=quantity_delta,
        balance_after=new_balance,
        reference_type=reference_type,
        reference_id=reference_id,
        reason=cleaned_reason or None,
        created_by=actor.user_id if actor is not None else None,
    )
    session.add(entry)
    session.flush()
    return entry


def create_batch(
    session: Session,
    *,
    product_id: uuid.UUID,
    batch_no: str,
    expiry_date: date,
    mrp_paise: int,
    purchase_rate_paise: int = 0,
    opening_qty_base: int = 0,
    rack: str | None = None,
    actor: Actor | None = None,
) -> Batch:
    """Create a batch. Opening stock, when given, adds an opening ledger row."""
    cleaned_no = _clean_text(batch_no, "Batch number", 40)
    _check_whole_number(mrp_paise, "MRP", minimum=1)
    _check_whole_number(purchase_rate_paise, "Purchase rate", minimum=0)
    _check_whole_number(opening_qty_base, "Opening quantity", minimum=0)
    cleaned_rack = _clean_optional_text(rack, "Rack", 20)
    with immediate_transaction(session):
        _get_product(session, product_id)
        duplicate = session.scalar(
            select(Batch).where(
                Batch.product_id == product_id,
                func.lower(Batch.batch_no) == cleaned_no.lower(),
                Batch.expiry_date == expiry_date,
            )
        )
        if duplicate is not None:
            raise InvalidInputError("This product already has a batch with this number and expiry.")
        batch = Batch(
            product_id=product_id,
            batch_no=cleaned_no,
            expiry_date=expiry_date,
            mrp_paise=mrp_paise,
            purchase_rate_paise=purchase_rate_paise,
            qty_on_hand=0,
            rack=cleaned_rack,
        )
        session.add(batch)
        session.flush()
        if opening_qty_base > 0:
            record_movement(
                session,
                batch=batch,
                movement_type="opening",
                quantity_delta=opening_qty_base,
                reason="Opening stock",
                actor=actor,
            )
        append_audit_entry(
            session,
            action=ACTION_BATCH_CREATED,
            actor=actor,
            entity_type="batch",
            entity_id=str(batch.id),
            summary=f"Created batch {cleaned_no}",
            detail={
                "product_id": str(product_id),
                "expiry_date": expiry_date.isoformat(),
                "opening_qty_base": opening_qty_base,
                "rack": cleaned_rack,
            },
        )
    return batch


def update_batch(
    session: Session,
    batch_id: uuid.UUID,
    *,
    mrp_paise: int | None = None,
    purchase_rate_paise: int | None = None,
    rack: str | None = None,
    clear_rack: bool = False,
    actor: Actor | None = None,
) -> Batch:
    """Change MRP, purchase rate or rack. Batch number, expiry and stock do not change."""
    with immediate_transaction(session):
        batch = _get_batch(session, batch_id)
        changes: list[str] = []
        if clear_rack:
            if batch.rack is not None:
                batch.rack = None
                changes.append("rack")
        elif rack is not None:
            cleaned_rack = _clean_optional_text(rack, "Rack", 20)
            if cleaned_rack != batch.rack:
                batch.rack = cleaned_rack
                changes.append("rack")
        if mrp_paise is not None:
            _check_whole_number(mrp_paise, "MRP", minimum=1)
            if mrp_paise != batch.mrp_paise:
                batch.mrp_paise = mrp_paise
                changes.append("mrp_paise")
        if purchase_rate_paise is not None:
            _check_whole_number(purchase_rate_paise, "Purchase rate", minimum=0)
            if purchase_rate_paise != batch.purchase_rate_paise:
                batch.purchase_rate_paise = purchase_rate_paise
                changes.append("purchase_rate_paise")
        append_audit_entry(
            session,
            action=ACTION_BATCH_UPDATED,
            actor=actor,
            entity_type="batch",
            entity_id=str(batch.id),
            summary=f"Updated batch {batch.batch_no}",
            detail={"changed_fields": sorted(changes)},
        )
    return batch


def post_stock_movement(
    session: Session,
    *,
    batch_id: uuid.UUID,
    movement_type: str,
    quantity_delta: int,
    reference_type: str | None = None,
    reference_id: str | None = None,
    reason: str | None = None,
    actor: Actor | None = None,
) -> StockLedger:
    """Post one movement to a batch in its own transaction."""
    with immediate_transaction(session):
        batch = _get_batch(session, batch_id)
        return record_movement(
            session,
            batch=batch,
            movement_type=movement_type,
            quantity_delta=quantity_delta,
            reference_type=reference_type,
            reference_id=reference_id,
            reason=reason,
            actor=actor,
        )


def adjust_stock(
    session: Session,
    *,
    batch_id: uuid.UUID,
    quantity_delta: int,
    reason: str,
    reason_code: str = "other",
    actor: Actor | None = None,
) -> StockLedger:
    """Post a manual stock adjustment with a reason code and a required reason."""
    cleaned_reason = _clean_text(reason, "Adjustment reason", 200)
    cleaned_code = _validate_reason_code(reason_code)
    _check_whole_number(quantity_delta, "Quantity change", minimum=-1_000_000_000)
    if quantity_delta == 0:
        raise InvalidInputError("Quantity change must not be zero.")
    movement_type = "adjustment_in" if quantity_delta > 0 else "adjustment_out"
    with immediate_transaction(session):
        batch = _get_batch(session, batch_id)
        entry = record_movement(
            session,
            batch=batch,
            movement_type=movement_type,
            quantity_delta=quantity_delta,
            reason=cleaned_reason,
            actor=actor,
        )
        append_audit_entry(
            session,
            action=ACTION_STOCK_ADJUSTED,
            actor=actor,
            entity_type="batch",
            entity_id=str(batch.id),
            summary=f"Adjusted stock of batch {batch.batch_no} by {quantity_delta}",
            detail={
                "ledger_id": str(entry.id),
                "movement_type": movement_type,
                "quantity_delta": quantity_delta,
                "balance_after": entry.balance_after,
                "reason": cleaned_reason,
                "reason_code": cleaned_code,
            },
        )
        return entry


def adjustment_value(session: Session, batch_id: uuid.UUID, quantity_delta: int) -> int:
    """Stock value of an adjustment at the batch purchase rate, in paise."""
    batch = _get_batch(session, batch_id)
    return abs(quantity_delta) * batch.purchase_rate_paise


def quarantine_batch(
    session: Session,
    batch_id: uuid.UUID,
    *,
    reason: str,
    actor: Actor | None = None,
) -> Batch:
    """Move a batch to quarantine. Stock stays in the batch but cannot be sold."""
    cleaned_reason = _clean_text(reason, "Quarantine reason", 200)
    with immediate_transaction(session):
        batch = _get_batch(session, batch_id)
        if batch.is_quarantined:
            raise InvalidInputError("Batch is already quarantined.")
        batch.is_quarantined = True
        batch.quarantine_reason = cleaned_reason
        batch.quarantined_at = utc_now()
        append_audit_entry(
            session,
            action=ACTION_BATCH_QUARANTINED,
            actor=actor,
            entity_type="batch",
            entity_id=str(batch.id),
            summary=f"Quarantined batch {batch.batch_no}",
            detail={"reason": cleaned_reason},
        )
    return batch


def release_batch(
    session: Session,
    batch_id: uuid.UUID,
    *,
    note: str | None = None,
    actor: Actor | None = None,
) -> Batch:
    """Release a quarantined batch back to sellable stock."""
    cleaned_note = _clean_optional_text(note, "Release note", 200)
    with immediate_transaction(session):
        batch = _get_batch(session, batch_id)
        if not batch.is_quarantined:
            raise InvalidInputError("Batch is not quarantined.")
        batch.is_quarantined = False
        batch.quarantine_reason = None
        batch.quarantined_at = None
        append_audit_entry(
            session,
            action=ACTION_BATCH_RELEASED,
            actor=actor,
            entity_type="batch",
            entity_id=str(batch.id),
            summary=f"Released batch {batch.batch_no} from quarantine",
            detail={"note": cleaned_note},
        )
    return batch
