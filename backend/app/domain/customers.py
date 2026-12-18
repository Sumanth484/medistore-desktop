"""Customers and credit: master records, collections, credit ledger and ageing.

A customer stores only a name, a phone number, an optional credit limit and an
active flag. Credit sales add to the customer due, collections and credit
refunds reduce it. Ageing applies collections and credit refunds to the oldest
unpaid invoice first.
"""

from __future__ import annotations

import re
import uuid
from dataclasses import dataclass
from datetime import date

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.audit.service import (
    ACTION_CUSTOMER_CREATED,
    ACTION_CUSTOMER_PAYMENT_RECORDED,
    ACTION_CUSTOMER_UPDATED,
    Actor,
    append_audit_entry,
)
from app.common.clock import utc_now
from app.db.models import (
    Customer,
    CustomerLedger,
    CustomerPayment,
    SaleInvoice,
)
from app.db.transaction import immediate_transaction
from app.domain.billing import PAYMENT_MODES
from app.domain.credit import ENTRY_COLLECTION, customer_balance, post_credit_entry
from app.domain.errors import InvalidInputError, NotFoundError

PHONE_PATTERN = re.compile(r"^[0-9+\-\s()]{3,30}$")


@dataclass(frozen=True)
class CustomerAgeing:
    customer_id: uuid.UUID
    customer_name: str
    phone: str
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


def _check_whole(value: int, label: str, *, minimum: int) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise InvalidInputError(f"{label} must be a whole number.")
    if value < minimum:
        raise InvalidInputError(f"{label} must be {minimum} or more.")
    return value


def _validate_phone(phone: str) -> str:
    cleaned = _clean_text(phone, "Customer phone", 30)
    if PHONE_PATTERN.fullmatch(cleaned) is None:
        raise InvalidInputError("Phone has an unsupported character.")
    return cleaned


def _get_customer(session: Session, customer_id: uuid.UUID) -> Customer:
    customer = session.get(Customer, customer_id)
    if customer is None:
        raise NotFoundError("Customer not found.")
    return customer


def list_customers(
    session: Session, *, search: str | None = None, include_inactive: bool = False
) -> list[Customer]:
    stmt = select(Customer).order_by(Customer.name)
    if not include_inactive:
        stmt = stmt.where(Customer.is_active.is_(True))
    if search is not None and search.strip():
        term = f"%{search.strip().lower()}%"
        stmt = stmt.where(
            func.lower(Customer.name).like(term) | func.lower(Customer.phone).like(term)
        )
    return list(session.scalars(stmt).all())


def get_customer(session: Session, customer_id: uuid.UUID) -> Customer:
    return _get_customer(session, customer_id)


def create_customer(
    session: Session,
    *,
    name: str,
    phone: str,
    credit_limit_paise: int = 0,
    actor: Actor | None = None,
) -> Customer:
    cleaned_name = _clean_text(name, "Customer name", 120)
    cleaned_phone = _validate_phone(phone)
    _check_whole(credit_limit_paise, "Credit limit", minimum=0)
    with immediate_transaction(session):
        duplicate = session.scalar(
            select(Customer).where(func.lower(Customer.phone) == cleaned_phone.lower())
        )
        if duplicate is not None:
            raise InvalidInputError("A customer with this phone already exists.")
        customer = Customer(
            name=cleaned_name,
            phone=cleaned_phone,
            credit_limit_paise=credit_limit_paise,
            is_active=True,
        )
        session.add(customer)
        session.flush()
        append_audit_entry(
            session,
            action=ACTION_CUSTOMER_CREATED,
            actor=actor,
            entity_type="customer",
            entity_id=str(customer.id),
            summary=f"Created customer {cleaned_name}",
            detail={"credit_limit_paise": credit_limit_paise},
        )
    return customer


def update_customer(
    session: Session,
    customer_id: uuid.UUID,
    *,
    name: str | None = None,
    phone: str | None = None,
    credit_limit_paise: int | None = None,
    is_active: bool | None = None,
    actor: Actor | None = None,
) -> Customer:
    with immediate_transaction(session):
        customer = _get_customer(session, customer_id)
        changes: list[str] = []
        if name is not None:
            cleaned_name = _clean_text(name, "Customer name", 120)
            if cleaned_name != customer.name:
                customer.name = cleaned_name
                changes.append("name")
        if phone is not None:
            cleaned_phone = _validate_phone(phone)
            duplicate = session.scalar(
                select(Customer).where(
                    func.lower(Customer.phone) == cleaned_phone.lower(),
                    Customer.id != customer.id,
                )
            )
            if duplicate is not None:
                raise InvalidInputError("A customer with this phone already exists.")
            if cleaned_phone != customer.phone:
                customer.phone = cleaned_phone
                changes.append("phone")
        if credit_limit_paise is not None:
            _check_whole(credit_limit_paise, "Credit limit", minimum=0)
            if credit_limit_paise != customer.credit_limit_paise:
                customer.credit_limit_paise = credit_limit_paise
                changes.append("credit_limit_paise")
        if is_active is not None and is_active != customer.is_active:
            customer.is_active = is_active
            changes.append("is_active")
        append_audit_entry(
            session,
            action=ACTION_CUSTOMER_UPDATED,
            actor=actor,
            entity_type="customer",
            entity_id=str(customer.id),
            summary=f"Updated customer {customer.name}",
            detail={"changed_fields": sorted(changes)},
        )
    return customer


def record_customer_payment(
    session: Session,
    *,
    customer_id: uuid.UUID,
    amount_paise: int,
    received_on: date,
    mode: str,
    reference: str | None = None,
    note: str | None = None,
    actor: Actor | None = None,
) -> CustomerPayment:
    """Collect money from a customer. It cannot be more than the dues."""
    _check_whole(amount_paise, "Payment amount", minimum=1)
    cleaned_mode = mode.strip().lower()
    if cleaned_mode not in PAYMENT_MODES:
        raise InvalidInputError("Payment mode must be cash, card, upi, bank, cheque or other.")
    cleaned_reference = _clean_optional(reference, "Payment reference", 60)
    cleaned_note = _clean_optional(note, "Payment note", 200)
    with immediate_transaction(session):
        customer = _get_customer(session, customer_id)
        balance = customer_balance(session, customer.id)
        if amount_paise > balance:
            raise InvalidInputError(f"Payment is more than the customer dues of {balance} paise.")
        payment = CustomerPayment(
            customer_id=customer.id,
            amount_paise=amount_paise,
            received_on=received_on,
            mode=cleaned_mode,
            reference=cleaned_reference,
            note=cleaned_note,
            created_by=actor.user_id if actor is not None else None,
        )
        session.add(payment)
        session.flush()
        post_credit_entry(
            session,
            customer_id=customer.id,
            entry_type=ENTRY_COLLECTION,
            entry_date=received_on,
            amount_paise=-amount_paise,
            reference_type="customer_payment",
            reference_id=str(payment.id),
            note=cleaned_note,
            actor=actor,
        )
        append_audit_entry(
            session,
            action=ACTION_CUSTOMER_PAYMENT_RECORDED,
            actor=actor,
            entity_type="customer_payment",
            entity_id=str(payment.id),
            summary=f"Collected {amount_paise} paise from {customer.name}",
            detail={
                "customer_id": str(customer.id),
                "amount_paise": amount_paise,
                "mode": cleaned_mode,
            },
        )
    return payment


def list_customer_payments(session: Session, customer_id: uuid.UUID) -> list[CustomerPayment]:
    _get_customer(session, customer_id)
    stmt = (
        select(CustomerPayment)
        .where(CustomerPayment.customer_id == customer_id)
        .order_by(CustomerPayment.received_on.desc(), CustomerPayment.id.desc())
    )
    return list(session.scalars(stmt).all())


def customer_ledger_entries(
    session: Session, customer_id: uuid.UUID, *, limit: int = 100
) -> list[CustomerLedger]:
    _get_customer(session, customer_id)
    bounded = max(1, min(limit, 500))
    stmt = (
        select(CustomerLedger)
        .where(CustomerLedger.customer_id == customer_id)
        .order_by(CustomerLedger.created_at.desc(), CustomerLedger.id.desc())
        .limit(bounded)
    )
    return list(session.scalars(stmt).all())


def customer_ageing(session: Session, as_of: date | None = None) -> list[CustomerAgeing]:
    """Customer dues split into age buckets. Credits reduce the oldest invoice first."""
    day = as_of or utc_now().date()
    customers = session.scalars(select(Customer).order_by(Customer.name)).all()
    result: list[CustomerAgeing] = []
    for customer in customers:
        invoices = session.scalars(
            select(SaleInvoice)
            .where(
                SaleInvoice.customer_id == customer.id,
                SaleInvoice.status == "finalised",
            )
            .order_by(SaleInvoice.sale_date, SaleInvoice.id)
        ).all()
        if not invoices:
            continue
        credit_total = session.scalar(
            select(func.coalesce(func.sum(CustomerLedger.amount_paise), 0)).where(
                CustomerLedger.customer_id == customer.id,
                CustomerLedger.amount_paise < 0,
            )
        )
        credits = -int(credit_total or 0)
        current = 0
        days_31_60 = 0
        days_61_90 = 0
        over_90 = 0
        for invoice in invoices:
            open_amount = invoice.total_paise - invoice.paid_paise
            if open_amount <= 0:
                continue
            if credits > 0:
                used = min(credits, open_amount)
                credits -= used
                open_amount -= used
            if open_amount <= 0:
                continue
            age = (day - invoice.sale_date).days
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
                CustomerAgeing(
                    customer_id=customer.id,
                    customer_name=customer.name,
                    phone=customer.phone,
                    outstanding_paise=outstanding,
                    current_paise=current,
                    days_31_60_paise=days_31_60,
                    days_61_90_paise=days_61_90,
                    over_90_paise=over_90,
                )
            )
    return result
