"""Dated GST rate table. Rates are stored in basis points: 12% = 1200."""

from __future__ import annotations

import uuid
from datetime import date
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.audit.service import (
    ACTION_TAX_RATE_CREATED,
    ACTION_TAX_RATE_UPDATED,
    Actor,
    append_audit_entry,
)
from app.common.clock import utc_now
from app.db.models import TaxRate
from app.db.transaction import immediate_transaction
from app.domain.errors import InvalidInputError, NotFoundError

MIN_RATE_BP = 0
MAX_RATE_BP = 10000


def format_rate_percent(rate_basis_points: int) -> str:
    """Return a plain percent string for messages, for example 1200 -> '12'."""
    return format((Decimal(rate_basis_points) / 100).normalize(), "f")


def _validate_rate(rate_basis_points: int) -> None:
    if isinstance(rate_basis_points, bool) or not isinstance(rate_basis_points, int):
        raise InvalidInputError("GST rate must be a whole number of basis points.")
    if not MIN_RATE_BP <= rate_basis_points <= MAX_RATE_BP:
        raise InvalidInputError("GST rate must be between 0 and 100 percent.")


def _validate_period(effective_from: date, effective_to: date | None) -> None:
    if effective_to is not None and effective_to < effective_from:
        raise InvalidInputError("Rate end date must not be before its start date.")


def _overlaps(
    first_from: date, first_to: date | None, second_from: date, second_to: date | None
) -> bool:
    first_ok = first_to is None or first_to >= second_from
    second_ok = second_to is None or second_to >= first_from
    return first_ok and second_ok


def _get_rate(session: Session, rate_id: uuid.UUID) -> TaxRate:
    rate = session.get(TaxRate, rate_id)
    if rate is None:
        raise NotFoundError("GST rate not found.")
    return rate


def _check_no_overlap(
    session: Session,
    rate_basis_points: int,
    effective_from: date,
    effective_to: date | None,
    exclude_id: uuid.UUID | None = None,
) -> None:
    rows = session.scalars(
        select(TaxRate).where(TaxRate.rate_basis_points == rate_basis_points)
    ).all()
    for row in rows:
        if exclude_id is not None and row.id == exclude_id:
            continue
        if _overlaps(effective_from, effective_to, row.effective_from, row.effective_to):
            raise InvalidInputError("This GST rate already has an overlapping period.")


def create_tax_rate(
    session: Session,
    *,
    name: str,
    rate_basis_points: int,
    effective_from: date,
    effective_to: date | None = None,
    actor: Actor | None = None,
) -> TaxRate:
    cleaned_name = name.strip()
    if not cleaned_name:
        raise InvalidInputError("GST rate name must not be empty.")
    _validate_rate(rate_basis_points)
    _validate_period(effective_from, effective_to)
    with immediate_transaction(session):
        _check_no_overlap(session, rate_basis_points, effective_from, effective_to)
        rate = TaxRate(
            name=cleaned_name,
            rate_basis_points=rate_basis_points,
            effective_from=effective_from,
            effective_to=effective_to,
        )
        session.add(rate)
        session.flush()
        append_audit_entry(
            session,
            action=ACTION_TAX_RATE_CREATED,
            actor=actor,
            entity_type="tax_rate",
            entity_id=str(rate.id),
            summary=f"Created GST rate {cleaned_name}",
            detail={
                "rate_basis_points": rate_basis_points,
                "effective_from": effective_from.isoformat(),
                "effective_to": effective_to.isoformat() if effective_to is not None else None,
            },
        )
    return rate


def update_tax_rate(
    session: Session,
    rate_id: uuid.UUID,
    *,
    name: str | None = None,
    effective_to: date | None = None,
    set_effective_to: bool = False,
    actor: Actor | None = None,
) -> TaxRate:
    """Change a rate's name or end date. The rate value and start date stay fixed."""
    with immediate_transaction(session):
        rate = _get_rate(session, rate_id)
        changes: list[str] = []
        new_name = rate.name
        if name is not None:
            new_name = name.strip()
            if not new_name:
                raise InvalidInputError("GST rate name must not be empty.")
            if new_name != rate.name:
                rate.name = new_name
                changes.append("name")
        if set_effective_to:
            _validate_period(rate.effective_from, effective_to)
            _check_no_overlap(
                session,
                rate.rate_basis_points,
                rate.effective_from,
                effective_to,
                exclude_id=rate.id,
            )
            if effective_to != rate.effective_to:
                rate.effective_to = effective_to
                changes.append("effective_to")
        append_audit_entry(
            session,
            action=ACTION_TAX_RATE_UPDATED,
            actor=actor,
            entity_type="tax_rate",
            entity_id=str(rate.id),
            summary=f"Updated GST rate {rate.name}",
            detail={"changed_fields": sorted(changes)},
        )
    return rate


def list_tax_rates(session: Session) -> list[TaxRate]:
    return list(
        session.scalars(
            select(TaxRate).order_by(TaxRate.effective_from.desc(), TaxRate.rate_basis_points)
        ).all()
    )


def find_active_rate(session: Session, rate_basis_points: int, on_date: date) -> TaxRate | None:
    """Return the rate row active on on_date for this rate, or None."""
    return session.scalar(
        select(TaxRate)
        .where(
            TaxRate.rate_basis_points == rate_basis_points,
            TaxRate.effective_from <= on_date,
            (TaxRate.effective_to.is_(None)) | (TaxRate.effective_to >= on_date),
        )
        .order_by(TaxRate.effective_from.desc())
        .limit(1)
    )


def ensure_active_rate(
    session: Session, rate_basis_points: int, on_date: date | None = None
) -> TaxRate:
    """Return the active rate row, or raise when the rate is not in the table."""
    day = on_date or utc_now().date()
    rate = find_active_rate(session, rate_basis_points, day)
    if rate is None:
        percent = format_rate_percent(rate_basis_points)
        raise InvalidInputError(
            f"GST rate {percent}% is not in the tax rate table for {day.isoformat()}."
        )
    return rate
