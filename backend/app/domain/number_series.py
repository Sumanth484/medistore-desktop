"""Document number series per financial year (April to March)."""

from __future__ import annotations

import re
import uuid
from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.audit.service import (
    ACTION_NUMBER_SERIES_CREATED,
    ACTION_NUMBER_SERIES_UPDATED,
    Actor,
    append_audit_entry,
)
from app.common.clock import utc_now
from app.db.models import NumberSeries
from app.db.transaction import immediate_transaction
from app.domain.errors import InvalidInputError, NotFoundError

DOC_TYPE_PATTERN = re.compile(r"^[a-z][a-z0-9_]{1,29}$")
FINANCIAL_YEAR_PATTERN = re.compile(r"^\d{4}-\d{2}$")


def current_financial_year(on_date: date | None = None) -> str:
    """Return the Indian financial year for a date: 1 April to 31 March."""
    day = on_date or utc_now().date()
    start = day.year if day.month >= 4 else day.year - 1
    return f"{start}-{(start + 1) % 100:02d}"


def _validate_doc_type(doc_type: str) -> str:
    cleaned = doc_type.strip().lower()
    if DOC_TYPE_PATTERN.fullmatch(cleaned) is None:
        raise InvalidInputError(
            "Document type must start with a letter and use 2 to 30 lowercase letters, "
            "digits or underscores."
        )
    return cleaned


def _validate_financial_year(financial_year: str) -> str:
    cleaned = financial_year.strip()
    if FINANCIAL_YEAR_PATTERN.fullmatch(cleaned) is None:
        raise InvalidInputError("Financial year must look like 2026-27.")
    return cleaned


def _validate_prefix(prefix: str) -> str:
    cleaned = prefix.strip()
    if len(cleaned) > 20:
        raise InvalidInputError("Prefix must have 20 characters or fewer.")
    return cleaned


def _validate_next_number(next_number: int) -> None:
    if isinstance(next_number, bool) or not isinstance(next_number, int):
        raise InvalidInputError("Next number must be a whole number.")
    if next_number < 1:
        raise InvalidInputError("Next number must be 1 or higher.")


def _validate_width(width: int) -> None:
    if isinstance(width, bool) or not isinstance(width, int):
        raise InvalidInputError("Width must be a whole number.")
    if not 1 <= width <= 10:
        raise InvalidInputError("Width must be between 1 and 10 digits.")


def _get_series(session: Session, series_id: uuid.UUID) -> NumberSeries:
    series = session.get(NumberSeries, series_id)
    if series is None:
        raise NotFoundError("Number series not found.")
    return series


def list_number_series(session: Session, doc_type: str | None = None) -> list[NumberSeries]:
    stmt = select(NumberSeries).order_by(NumberSeries.doc_type, NumberSeries.financial_year.desc())
    if doc_type is not None:
        stmt = stmt.where(NumberSeries.doc_type == _validate_doc_type(doc_type))
    return list(session.scalars(stmt).all())


def create_number_series(
    session: Session,
    *,
    doc_type: str,
    financial_year: str | None = None,
    prefix: str = "",
    next_number: int = 1,
    width: int = 4,
    actor: Actor | None = None,
) -> NumberSeries:
    cleaned_type = _validate_doc_type(doc_type)
    cleaned_year = _validate_financial_year(
        financial_year if financial_year is not None else current_financial_year()
    )
    cleaned_prefix = _validate_prefix(prefix)
    _validate_next_number(next_number)
    _validate_width(width)
    with immediate_transaction(session):
        existing = session.scalar(
            select(NumberSeries).where(
                NumberSeries.doc_type == cleaned_type,
                NumberSeries.financial_year == cleaned_year,
            )
        )
        if existing is not None:
            raise InvalidInputError(
                "A number series already exists for this document type and financial year."
            )
        series = NumberSeries(
            doc_type=cleaned_type,
            financial_year=cleaned_year,
            prefix=cleaned_prefix,
            next_number=next_number,
            width=width,
        )
        session.add(series)
        session.flush()
        append_audit_entry(
            session,
            action=ACTION_NUMBER_SERIES_CREATED,
            actor=actor,
            entity_type="number_series",
            entity_id=str(series.id),
            summary=f"Created number series {cleaned_type} for {cleaned_year}",
            detail={"doc_type": cleaned_type, "financial_year": cleaned_year},
        )
    return series


def take_next_number(
    session: Session,
    doc_type: str,
    *,
    on_date: date | None = None,
    default_prefix: str = "",
    default_width: int = 4,
) -> str:
    """Return the next formatted number and move the series forward.

    Call inside a write transaction. If no series exists for the document type
    and financial year, one is created with the given defaults.
    """
    cleaned_type = _validate_doc_type(doc_type)
    financial_year = current_financial_year(on_date)
    series = session.scalar(
        select(NumberSeries).where(
            NumberSeries.doc_type == cleaned_type,
            NumberSeries.financial_year == financial_year,
        )
    )
    if series is None:
        series = NumberSeries(
            doc_type=cleaned_type,
            financial_year=financial_year,
            prefix=_validate_prefix(default_prefix),
            next_number=1,
            width=default_width,
        )
        session.add(series)
        session.flush()
    number = series.next_number
    series.next_number = number + 1
    return f"{series.prefix}{str(number).zfill(series.width)}"


def update_number_series(
    session: Session,
    series_id: uuid.UUID,
    *,
    prefix: str | None = None,
    width: int | None = None,
    next_number: int | None = None,
    actor: Actor | None = None,
) -> NumberSeries:
    """Change the series. The next number can only move forward, never back."""
    with immediate_transaction(session):
        series = _get_series(session, series_id)
        changes: list[str] = []
        if prefix is not None:
            cleaned_prefix = _validate_prefix(prefix)
            if cleaned_prefix != series.prefix:
                series.prefix = cleaned_prefix
                changes.append("prefix")
        if width is not None:
            _validate_width(width)
            if width != series.width:
                series.width = width
                changes.append("width")
        if next_number is not None:
            _validate_next_number(next_number)
            if next_number < series.next_number:
                raise InvalidInputError("Next number cannot move backwards.")
            if next_number != series.next_number:
                series.next_number = next_number
                changes.append("next_number")
        append_audit_entry(
            session,
            action=ACTION_NUMBER_SERIES_UPDATED,
            actor=actor,
            entity_type="number_series",
            entity_id=str(series.id),
            summary=f"Updated number series {series.doc_type} for {series.financial_year}",
            detail={"changed_fields": sorted(changes)},
        )
    return series
