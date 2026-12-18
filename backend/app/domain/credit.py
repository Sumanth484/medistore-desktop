"""Customer credit ledger helpers.

The ledger is append-only. Each row stores a signed amount in paise: a credit
sale adds to what the customer owes (positive), and a collection or a credit
refund reduces it (negative). The balance can never go below zero.
"""

from __future__ import annotations

import uuid
from datetime import date

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.audit.service import Actor
from app.db.models import CustomerLedger
from app.domain.errors import InvalidInputError

ENTRY_SALE = "sale"
ENTRY_COLLECTION = "collection"
ENTRY_RETURN = "return"
ENTRY_TYPES = frozenset({ENTRY_SALE, ENTRY_COLLECTION, ENTRY_RETURN})


def customer_balance(session: Session, customer_id: uuid.UUID) -> int:
    """Amount the customer currently owes, in paise."""
    total = session.scalar(
        select(func.coalesce(func.sum(CustomerLedger.amount_paise), 0)).where(
            CustomerLedger.customer_id == customer_id
        )
    )
    return int(total or 0)


def post_credit_entry(
    session: Session,
    *,
    customer_id: uuid.UUID,
    entry_type: str,
    entry_date: date,
    amount_paise: int,
    reference_type: str | None = None,
    reference_id: str | None = None,
    note: str | None = None,
    actor: Actor | None = None,
) -> CustomerLedger:
    """Append one row to the credit ledger. Call inside a write transaction."""
    if entry_type not in ENTRY_TYPES:
        raise InvalidInputError("Unknown credit entry type.")
    if isinstance(amount_paise, bool) or not isinstance(amount_paise, int) or amount_paise == 0:
        raise InvalidInputError("Credit amount must be a whole number that is not zero.")
    if entry_type == ENTRY_SALE and amount_paise < 0:
        raise InvalidInputError("A credit sale must add to the customer due.")
    if entry_type != ENTRY_SALE and amount_paise > 0:
        raise InvalidInputError("This entry must reduce the customer due.")
    balance = customer_balance(session, customer_id)
    new_balance = balance + amount_paise
    if new_balance < 0:
        raise InvalidInputError("Entry is more than the customer dues.")
    cleaned_note = note.strip() if note is not None else ""
    if len(cleaned_note) > 200:
        raise InvalidInputError("Credit note text must have 200 characters or fewer.")
    entry = CustomerLedger(
        customer_id=customer_id,
        entry_type=entry_type,
        entry_date=entry_date,
        amount_paise=amount_paise,
        balance_after=new_balance,
        reference_type=reference_type,
        reference_id=reference_id,
        note=cleaned_note or None,
        created_by=actor.user_id if actor is not None else None,
    )
    session.add(entry)
    session.flush()
    return entry
