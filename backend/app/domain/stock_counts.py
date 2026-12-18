"""Physical stock counts by rack, with review and reconciliation.

A count takes a snapshot of every batch assigned to one rack. The counter
enters counted quantities. Review checks that every line is counted. The
reconciliation step posts one stock adjustment per batch with a difference,
so the system quantity matches the shelf. A count can only move forward:
draft -> reviewed -> reconciled.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.audit.service import (
    ACTION_STOCK_COUNT_COUNTED,
    ACTION_STOCK_COUNT_CREATED,
    ACTION_STOCK_COUNT_RECONCILED,
    ACTION_STOCK_COUNT_REVIEWED,
    Actor,
    append_audit_entry,
)
from app.common.clock import utc_now
from app.db.models import Batch, StockCount, StockCountLine
from app.db.transaction import immediate_transaction
from app.domain.errors import InvalidInputError, NotFoundError
from app.domain.stock import record_movement

COUNT_STATUSES = frozenset({"draft", "reviewed", "reconciled"})


@dataclass(frozen=True)
class CountLineInput:
    line_id: uuid.UUID
    counted_qty_base: int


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


def _get_count(session: Session, count_id: uuid.UUID) -> StockCount:
    count = session.get(StockCount, count_id)
    if count is None:
        raise NotFoundError("Stock count not found.")
    return count


def list_stock_counts(session: Session, *, status: str | None = None) -> list[StockCount]:
    stmt = select(StockCount).order_by(StockCount.created_at.desc(), StockCount.id.desc())
    if status is not None:
        cleaned = status.strip().lower()
        if cleaned not in COUNT_STATUSES:
            raise InvalidInputError("Status must be draft, reviewed or reconciled.")
        stmt = stmt.where(StockCount.status == cleaned)
    return list(session.scalars(stmt).all())


def get_stock_count(session: Session, count_id: uuid.UUID) -> StockCount:
    return _get_count(session, count_id)


def stock_count_lines(session: Session, count_id: uuid.UUID) -> list[StockCountLine]:
    stmt = (
        select(StockCountLine)
        .where(StockCountLine.count_id == count_id)
        .order_by(StockCountLine.position, StockCountLine.id)
    )
    return list(session.scalars(stmt).all())


def create_stock_count(
    session: Session,
    *,
    rack: str,
    note: str | None = None,
    actor: Actor | None = None,
) -> StockCount:
    """Start a draft count for every batch assigned to one rack."""
    cleaned_rack = _clean_text(rack, "Rack", 40)
    cleaned_note = _clean_optional(note, "Count note", 200)
    with immediate_transaction(session):
        batches = session.scalars(
            select(Batch)
            .where(func.lower(Batch.rack) == cleaned_rack.lower())
            .order_by(Batch.expiry_date, Batch.batch_no, Batch.id)
        ).all()
        if not batches:
            raise InvalidInputError("No batches are assigned to this rack.")
        count = StockCount(
            rack=cleaned_rack,
            status="draft",
            note=cleaned_note,
            created_by=actor.user_id if actor is not None else None,
        )
        session.add(count)
        session.flush()
        for position, batch in enumerate(batches, start=1):
            session.add(
                StockCountLine(
                    count_id=count.id,
                    position=position,
                    batch_id=batch.id,
                    product_id=batch.product_id,
                    system_qty_base=batch.qty_on_hand,
                )
            )
        session.flush()
        append_audit_entry(
            session,
            action=ACTION_STOCK_COUNT_CREATED,
            actor=actor,
            entity_type="stock_count",
            entity_id=str(count.id),
            summary=f"Created stock count for rack {cleaned_rack}",
            detail={"rack": cleaned_rack, "lines": len(batches)},
        )
    return count


def update_stock_count_counts(
    session: Session,
    count_id: uuid.UUID,
    lines: list[CountLineInput],
    *,
    actor: Actor | None = None,
) -> StockCount:
    """Record counted quantities on a draft count."""
    if not lines:
        raise InvalidInputError("Enter at least one counted quantity.")
    with immediate_transaction(session):
        count = _get_count(session, count_id)
        if count.status != "draft":
            raise InvalidInputError("Only a draft stock count can be changed.")
        for item in lines:
            _check_whole(item.counted_qty_base, "Counted quantity", minimum=0)
            line = session.get(StockCountLine, item.line_id)
            if line is None or line.count_id != count.id:
                raise InvalidInputError("Count line does not belong to this stock count.")
            line.counted_qty_base = item.counted_qty_base
            line.difference_qty_base = item.counted_qty_base - line.system_qty_base
        count.counted_by = actor.user_id if actor is not None else None
        count.counted_at = utc_now()
        session.flush()
        append_audit_entry(
            session,
            action=ACTION_STOCK_COUNT_COUNTED,
            actor=actor,
            entity_type="stock_count",
            entity_id=str(count.id),
            summary=f"Recorded quantities for rack {count.rack}",
            detail={"rack": count.rack, "lines": len(lines)},
        )
    return count


def review_stock_count(
    session: Session, count_id: uuid.UUID, *, actor: Actor | None = None
) -> StockCount:
    with immediate_transaction(session):
        count = _get_count(session, count_id)
        if count.status != "draft":
            raise InvalidInputError("Only a draft stock count can be reviewed.")
        lines = stock_count_lines(session, count.id)
        if any(line.counted_qty_base is None for line in lines):
            raise InvalidInputError("Count every line before review.")
        differing = sum(1 for line in lines if line.difference_qty_base != 0)
        count.status = "reviewed"
        count.reviewed_by = actor.user_id if actor is not None else None
        count.reviewed_at = utc_now()
        append_audit_entry(
            session,
            action=ACTION_STOCK_COUNT_REVIEWED,
            actor=actor,
            entity_type="stock_count",
            entity_id=str(count.id),
            summary=f"Reviewed stock count for rack {count.rack}",
            detail={"rack": count.rack, "lines_with_difference": differing},
        )
    return count


def stock_count_difference_value(session: Session, count_id: uuid.UUID) -> int:
    """Value in paise of all quantity differences at batch purchase rate."""
    _get_count(session, count_id)
    value = 0
    for line in stock_count_lines(session, count_id):
        if line.difference_qty_base in (None, 0):
            continue
        batch = session.get(Batch, line.batch_id)
        if batch is None:
            continue
        value += abs(line.difference_qty_base) * batch.purchase_rate_paise
    return value


def reconcile_stock_count(
    session: Session, count_id: uuid.UUID, *, actor: Actor | None = None
) -> StockCount:
    """Post one adjustment for every line with a difference."""
    with immediate_transaction(session):
        count = _get_count(session, count_id)
        if count.status != "reviewed":
            raise InvalidInputError("Review the stock count before reconciliation.")
        lines = stock_count_lines(session, count.id)
        adjusted = 0
        for line in lines:
            difference = line.difference_qty_base or 0
            if difference == 0:
                continue
            batch = session.get(Batch, line.batch_id)
            if batch is None:
                raise NotFoundError("Batch not found.")
            movement_type = "adjustment_in" if difference > 0 else "adjustment_out"
            record_movement(
                session,
                batch=batch,
                movement_type=movement_type,
                quantity_delta=difference,
                reference_type="stock_count",
                reference_id=str(count.id),
                reason=f"Stock count rack {count.rack}",
                actor=actor,
            )
            adjusted += 1
        count.status = "reconciled"
        count.reconciled_by = actor.user_id if actor is not None else None
        count.reconciled_at = utc_now()
        session.flush()
        append_audit_entry(
            session,
            action=ACTION_STOCK_COUNT_RECONCILED,
            actor=actor,
            entity_type="stock_count",
            entity_id=str(count.id),
            summary=f"Reconciled stock count for rack {count.rack}",
            detail={"rack": count.rack, "lines_adjusted": adjusted},
        )
    return count
