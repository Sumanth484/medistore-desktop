"""Customer records on the licensing server."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.common.clock import utc_now
from app.db.models import Customer, Licence
from app.domain.admin_auth import AdminContext
from app.domain.audit import record_audit
from app.domain.errors import InvalidInputError, NotFoundError


def _clean_required(value: str, field: str, max_length: int) -> str:
    cleaned = value.strip()
    if not cleaned:
        raise InvalidInputError(f"{field} must not be empty.")
    if len(cleaned) > max_length:
        raise InvalidInputError(f"{field} must be {max_length} characters or fewer.")
    return cleaned


def _clean_optional(value: str | None, max_length: int) -> str | None:
    if value is None:
        return None
    cleaned = value.strip()
    if not cleaned:
        return None
    if len(cleaned) > max_length:
        raise InvalidInputError(f"Value must be {max_length} characters or fewer.")
    return cleaned


def _audit_fields(customer: Customer) -> dict[str, Any]:
    return {
        "name": customer.name,
        "contact_name": customer.contact_name,
        "phone": customer.phone,
        "email": customer.email,
        "address": customer.address,
        "notes": customer.notes,
        "is_active": customer.is_active,
    }


def get_customer(session: Session, customer_id: uuid.UUID) -> Customer:
    customer = session.get(Customer, customer_id)
    if customer is None:
        raise NotFoundError("Customer not found.")
    return customer


def list_customers(
    session: Session,
    *,
    search: str | None = None,
    is_active: bool | None = None,
) -> list[tuple[Customer, int]]:
    """Return (customer, licence count) rows, newest first."""
    statement = (
        select(Customer, func.count(Licence.id))
        .outerjoin(Licence, Licence.customer_id == Customer.id)
        .group_by(Customer.id)
        .order_by(Customer.name, Customer.id)
    )
    if search and search.strip():
        pattern = f"%{search.strip()}%"
        statement = statement.where(
            or_(
                Customer.name.ilike(pattern),
                Customer.phone.ilike(pattern),
                Customer.email.ilike(pattern),
            )
        )
    if is_active is not None:
        statement = statement.where(Customer.is_active.is_(is_active))
    return [(row[0], int(row[1])) for row in session.execute(statement).all()]


def create_customer(
    session: Session,
    *,
    admin: AdminContext,
    name: str,
    contact_name: str | None = None,
    phone: str | None = None,
    email: str | None = None,
    address: str | None = None,
    notes: str | None = None,
    now: datetime | None = None,
) -> Customer:
    current = now or utc_now()
    customer = Customer(
        name=_clean_required(name, "Name", 200),
        contact_name=_clean_optional(contact_name, 160),
        phone=_clean_optional(phone, 60),
        email=_clean_optional(email, 200),
        address=_clean_optional(address, 2000),
        notes=_clean_optional(notes, 2000),
        is_active=True,
        created_at=current,
        updated_at=current,
    )
    session.add(customer)
    session.flush()
    record_audit(
        session,
        admin_id=admin.admin_id,
        admin_username=admin.username,
        action="customer.created",
        target_type="customer",
        target_id=str(customer.id),
        summary=f"Created customer {customer.name}",
        after=_audit_fields(customer),
        now=current,
    )
    session.commit()
    return customer


def update_customer(
    session: Session,
    *,
    admin: AdminContext,
    customer_id: uuid.UUID,
    changes: dict[str, Any],
    now: datetime | None = None,
) -> Customer:
    current = now or utc_now()
    customer = get_customer(session, customer_id)
    before = _audit_fields(customer)
    if "name" in changes:
        customer.name = _clean_required(str(changes["name"]), "Name", 200)
    if "contact_name" in changes:
        value = changes["contact_name"]
        customer.contact_name = _clean_optional(str(value) if value is not None else None, 160)
    if "phone" in changes:
        value = changes["phone"]
        customer.phone = _clean_optional(str(value) if value is not None else None, 60)
    if "email" in changes:
        value = changes["email"]
        customer.email = _clean_optional(str(value) if value is not None else None, 200)
    if "address" in changes:
        value = changes["address"]
        customer.address = _clean_optional(str(value) if value is not None else None, 2000)
    if "notes" in changes:
        value = changes["notes"]
        customer.notes = _clean_optional(str(value) if value is not None else None, 2000)
    if "is_active" in changes:
        customer.is_active = bool(changes["is_active"])
    customer.updated_at = current
    record_audit(
        session,
        admin_id=admin.admin_id,
        admin_username=admin.username,
        action="customer.updated",
        target_type="customer",
        target_id=str(customer.id),
        summary=f"Updated customer {customer.name}",
        before=before,
        after=_audit_fields(customer),
        now=current,
    )
    session.commit()
    return customer
