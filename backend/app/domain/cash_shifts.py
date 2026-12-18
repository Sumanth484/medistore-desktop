"""Cash shifts for the counter drawer.

A shift opens with a float and closes with a counted amount. The expected
cash is the float plus cash sales, minus cash refunds, expenses and
withdrawals. The expected amount stays hidden while the shift is open, so the
cashier counts first. A count that differs from the expected amount needs a
note. One counter can have only one open shift.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.audit.service import (
    ACTION_CASH_MOVEMENT_RECORDED,
    ACTION_SHIFT_CLOSED,
    ACTION_SHIFT_OPENED,
    Actor,
    append_audit_entry,
)
from app.common.clock import utc_now
from app.db.models import (
    CashMovement,
    CashShift,
    SalePayment,
    SaleReturn,
)
from app.db.transaction import immediate_transaction
from app.domain.errors import InvalidInputError, NotFoundError

MOVEMENT_TYPES = frozenset({"expense", "withdrawal"})
SHIFT_STATUSES = frozenset({"open", "closed"})
DEFAULT_COUNTER_NAME = "Main"


@dataclass(frozen=True)
class ShiftReport:
    shift: CashShift
    cash_sales_paise: int
    cash_refunds_paise: int
    expenses_paise: int
    withdrawals_paise: int
    expected_cash_paise: int | None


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


def _get_shift(session: Session, shift_id: uuid.UUID) -> CashShift:
    shift = session.get(CashShift, shift_id)
    if shift is None:
        raise NotFoundError("Cash shift not found.")
    return shift


def _open_shift_for_counter(session: Session, counter_name: str) -> CashShift | None:
    return session.scalar(
        select(CashShift).where(
            CashShift.status == "open",
            func.lower(CashShift.counter_name) == counter_name.lower(),
        )
    )


def list_shifts(session: Session, *, status: str | None = None) -> list[CashShift]:
    stmt = select(CashShift).order_by(CashShift.opened_at.desc(), CashShift.id.desc())
    if status is not None:
        cleaned = status.strip().lower()
        if cleaned not in SHIFT_STATUSES:
            raise InvalidInputError("Status must be open or closed.")
        stmt = stmt.where(CashShift.status == cleaned)
    return list(session.scalars(stmt).all())


def get_shift(session: Session, shift_id: uuid.UUID) -> CashShift:
    return _get_shift(session, shift_id)


def current_open_shift(session: Session, counter_name: str = DEFAULT_COUNTER_NAME) -> CashShift:
    cleaned = _clean_text(counter_name, "Counter name", 40)
    shift = _open_shift_for_counter(session, cleaned)
    if shift is None:
        raise NotFoundError("No open shift for this counter.")
    return shift


def _window_totals(session: Session, shift: CashShift) -> tuple[int, int, int, int]:
    """Return cash sales, cash refunds, expenses and withdrawals for one shift."""
    start = shift.opened_at
    end = shift.closed_at if shift.closed_at is not None else utc_now()
    sales_total = session.scalar(
        select(func.coalesce(func.sum(SalePayment.amount_paise), 0)).where(
            SalePayment.mode == "cash",
            SalePayment.created_at >= start,
            SalePayment.created_at <= end,
        )
    )
    refunds_total = session.scalar(
        select(func.coalesce(func.sum(SaleReturn.total_paise), 0)).where(
            SaleReturn.refund_mode == "cash",
            SaleReturn.created_at >= start,
            SaleReturn.created_at <= end,
        )
    )
    expenses_total = session.scalar(
        select(func.coalesce(func.sum(CashMovement.amount_paise), 0)).where(
            CashMovement.shift_id == shift.id,
            CashMovement.movement_type == "expense",
        )
    )
    withdrawals_total = session.scalar(
        select(func.coalesce(func.sum(CashMovement.amount_paise), 0)).where(
            CashMovement.shift_id == shift.id,
            CashMovement.movement_type == "withdrawal",
        )
    )
    return (
        int(sales_total or 0),
        int(refunds_total or 0),
        int(expenses_total or 0),
        int(withdrawals_total or 0),
    )


def _expected_cash(
    opening_float_paise: int,
    cash_sales_paise: int,
    cash_refunds_paise: int,
    expenses_paise: int,
    withdrawals_paise: int,
) -> int:
    return (
        opening_float_paise
        + cash_sales_paise
        - cash_refunds_paise
        - expenses_paise
        - withdrawals_paise
    )


def shift_report(session: Session, shift: CashShift) -> ShiftReport:
    """Build the shift totals. The expected cash stays hidden while the shift is open."""
    sales, refunds, expenses, withdrawals = _window_totals(session, shift)
    if shift.status == "closed" and shift.expected_cash_paise is not None:
        expected: int | None = shift.expected_cash_paise
    else:
        expected = None
    return ShiftReport(
        shift=shift,
        cash_sales_paise=sales,
        cash_refunds_paise=refunds,
        expenses_paise=expenses,
        withdrawals_paise=withdrawals,
        expected_cash_paise=expected,
    )


def open_shift(
    session: Session,
    *,
    counter_name: str = DEFAULT_COUNTER_NAME,
    opening_float_paise: int = 0,
    actor: Actor | None = None,
) -> CashShift:
    cleaned_counter = _clean_text(counter_name, "Counter name", 40)
    _check_whole(opening_float_paise, "Opening float", minimum=0)
    with immediate_transaction(session):
        existing = _open_shift_for_counter(session, cleaned_counter)
        if existing is not None:
            raise InvalidInputError(f"Counter {cleaned_counter} already has an open shift.")
        shift = CashShift(
            counter_name=cleaned_counter,
            status="open",
            opening_float_paise=opening_float_paise,
            opened_by=actor.user_id if actor is not None else None,
            opened_at=utc_now(),
        )
        session.add(shift)
        session.flush()
        append_audit_entry(
            session,
            action=ACTION_SHIFT_OPENED,
            actor=actor,
            entity_type="cash_shift",
            entity_id=str(shift.id),
            summary=f"Opened cash shift on {cleaned_counter}",
            detail={
                "counter_name": cleaned_counter,
                "opening_float_paise": opening_float_paise,
            },
        )
    return shift


def record_cash_movement(
    session: Session,
    *,
    shift_id: uuid.UUID,
    movement_type: str,
    amount_paise: int,
    reason: str,
    reference: str | None = None,
    happened_at: datetime | None = None,
    actor: Actor | None = None,
) -> CashMovement:
    cleaned_type = movement_type.strip().lower()
    if cleaned_type not in MOVEMENT_TYPES:
        raise InvalidInputError("Movement type must be expense or withdrawal.")
    _check_whole(amount_paise, "Amount", minimum=1)
    cleaned_reason = _clean_text(reason, "Movement reason", 200)
    cleaned_reference = _clean_optional(reference, "Movement reference", 60)
    with immediate_transaction(session):
        shift = _get_shift(session, shift_id)
        if shift.status != "open":
            raise InvalidInputError("Shift is closed.")
        movement = CashMovement(
            shift_id=shift.id,
            movement_type=cleaned_type,
            amount_paise=amount_paise,
            happened_at=happened_at if happened_at is not None else utc_now(),
            reason=cleaned_reason,
            reference=cleaned_reference,
            created_by=actor.user_id if actor is not None else None,
        )
        session.add(movement)
        session.flush()
        append_audit_entry(
            session,
            action=ACTION_CASH_MOVEMENT_RECORDED,
            actor=actor,
            entity_type="cash_movement",
            entity_id=str(movement.id),
            summary=f"Recorded cash {cleaned_type} of {amount_paise} paise",
            detail={
                "shift_id": str(shift.id),
                "movement_type": cleaned_type,
                "amount_paise": amount_paise,
            },
        )
    return movement


def list_cash_movements(session: Session, shift_id: uuid.UUID) -> list[CashMovement]:
    _get_shift(session, shift_id)
    stmt = (
        select(CashMovement)
        .where(CashMovement.shift_id == shift_id)
        .order_by(CashMovement.happened_at.desc(), CashMovement.id.desc())
    )
    return list(session.scalars(stmt).all())


def close_shift(
    session: Session,
    shift_id: uuid.UUID,
    *,
    counted_cash_paise: int,
    closing_note: str | None = None,
    actor: Actor | None = None,
) -> CashShift:
    """Close a shift with the counted cash. A difference from expected needs a note."""
    _check_whole(counted_cash_paise, "Counted cash", minimum=0)
    cleaned_note = _clean_optional(closing_note, "Closing note", 200)
    with immediate_transaction(session):
        shift = _get_shift(session, shift_id)
        if shift.status != "open":
            raise InvalidInputError("Shift is already closed.")
        now = utc_now()
        shift.closed_at = now
        shift.closed_by = actor.user_id if actor is not None else None
        sales, refunds, expenses, withdrawals = _window_totals(session, shift)
        expected = _expected_cash(shift.opening_float_paise, sales, refunds, expenses, withdrawals)
        difference = counted_cash_paise - expected
        if difference != 0 and cleaned_note is None:
            raise InvalidInputError(
                "Closing note is required when the count is different from the expected cash."
            )
        shift.status = "closed"
        shift.expected_cash_paise = expected
        shift.counted_cash_paise = counted_cash_paise
        shift.difference_paise = difference
        shift.closing_note = cleaned_note
        session.flush()
        append_audit_entry(
            session,
            action=ACTION_SHIFT_CLOSED,
            actor=actor,
            entity_type="cash_shift",
            entity_id=str(shift.id),
            summary=f"Closed cash shift on {shift.counter_name}",
            detail={
                "expected_cash_paise": expected,
                "counted_cash_paise": counted_cash_paise,
                "difference_paise": difference,
            },
        )
    return shift
