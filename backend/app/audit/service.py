"""Append-only hash-chained audit log.

Each entry stores the hash of the previous entry and its own SHA-256 hash over
all fields. Changing or removing an entry breaks the chain check. The head hash
can be printed on the day-close slip as an external anchor.
"""

from __future__ import annotations

import hashlib
import json
import uuid
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.common.clock import to_utc, utc_now
from app.common.ids import new_uuid7
from app.db.models import AuditLog

GENESIS_HASH = "0" * 64

ACTION_LOGIN = "auth.login"
ACTION_LOGIN_FAILED = "auth.login_failed"
ACTION_ACCOUNT_LOCKED = "auth.account_locked"
ACTION_LOGOUT = "auth.logout"
ACTION_SESSION_UNLOCKED = "auth.session_unlocked"
ACTION_OWNER_CREATED = "user.owner_created"
ACTION_USER_CREATED = "user.created"
ACTION_USER_UPDATED = "user.updated"
ACTION_PASSWORD_RESET = "user.password_reset"
ACTION_PASSWORD_CHANGED = "user.password_changed"
ACTION_USER_UNLOCKED = "user.unlocked"
ACTION_ROLE_PERMISSIONS_UPDATED = "role.permissions_updated"
ACTION_SETTINGS_UPDATED = "setting.updated"
ACTION_MANUFACTURER_CREATED = "manufacturer.created"
ACTION_MANUFACTURER_UPDATED = "manufacturer.updated"
ACTION_SALT_CREATED = "salt.created"
ACTION_SALT_UPDATED = "salt.updated"
ACTION_PRODUCT_CREATED = "product.created"
ACTION_PRODUCT_UPDATED = "product.updated"
ACTION_PACK_UNIT_CREATED = "pack_unit.created"
ACTION_PACK_UNIT_UPDATED = "pack_unit.updated"
ACTION_PACK_UNIT_DELETED = "pack_unit.deleted"
ACTION_TAX_RATE_CREATED = "tax_rate.created"
ACTION_TAX_RATE_UPDATED = "tax_rate.updated"
ACTION_NUMBER_SERIES_CREATED = "number_series.created"
ACTION_NUMBER_SERIES_UPDATED = "number_series.updated"
ACTION_BATCH_CREATED = "batch.created"
ACTION_BATCH_UPDATED = "batch.updated"
ACTION_STOCK_ADJUSTED = "stock.adjusted"
ACTION_SUPPLIER_CREATED = "supplier.created"
ACTION_SUPPLIER_UPDATED = "supplier.updated"
ACTION_PURCHASE_POSTED = "purchase.posted"
ACTION_SUPPLIER_PAYMENT_RECORDED = "supplier_payment.recorded"
ACTION_PURCHASE_RETURN_POSTED = "purchase_return.posted"
ACTION_BILL_HELD = "sale.held"
ACTION_BILL_HELD_UPDATED = "sale.held_updated"
ACTION_BILL_DISCARDED = "sale.held_discarded"
ACTION_SALE_FINALISED = "sale.finalised"
ACTION_SALE_RETURNED = "sale.returned"
ACTION_CUSTOMER_CREATED = "customer.created"
ACTION_CUSTOMER_UPDATED = "customer.updated"
ACTION_CUSTOMER_PAYMENT_RECORDED = "customer_payment.recorded"
ACTION_SHIFT_OPENED = "cash_shift.opened"
ACTION_SHIFT_CLOSED = "cash_shift.closed"
ACTION_CASH_MOVEMENT_RECORDED = "cash_movement.recorded"
ACTION_BATCH_QUARANTINED = "batch.quarantined"
ACTION_BATCH_RELEASED = "batch.released"
ACTION_STOCK_COUNT_CREATED = "stock_count.created"
ACTION_STOCK_COUNT_COUNTED = "stock_count.counted"
ACTION_STOCK_COUNT_REVIEWED = "stock_count.reviewed"
ACTION_STOCK_COUNT_RECONCILED = "stock_count.reconciled"
ACTION_BACKUP_CREATED = "backup.created"
ACTION_BACKUP_RESTORED = "backup.restored"
ACTION_BACKUP_DELETED = "backup.deleted"
ACTION_LICENCE_ACTIVATED = "licence.activated"
ACTION_UPDATE_VERIFIED = "update.verified"


@dataclass(frozen=True)
class Actor:
    """Who did the action. Both fields stay empty for system actions."""

    user_id: uuid.UUID | None
    username: str | None


@dataclass(frozen=True)
class ChainCheck:
    """Result of walking the audit chain."""

    valid: bool
    entries: int
    broken_at_seq: int | None
    head_hash: str


def _canonical_detail(detail: dict[str, object] | None) -> str | None:
    if detail is None:
        return None
    return json.dumps(detail, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


def compute_entry_hash(
    *,
    seq: int,
    created_at: datetime,
    user_id: uuid.UUID | None,
    username: str | None,
    action: str,
    entity_type: str | None,
    entity_id: str | None,
    summary: str,
    detail: str | None,
    prev_hash: str,
) -> str:
    """Return the SHA-256 hex hash over all stored fields plus the previous hash."""
    payload = {
        "seq": seq,
        "created_at": to_utc(created_at).isoformat(timespec="microseconds"),
        "user_id": str(user_id) if user_id is not None else None,
        "username": username,
        "action": action,
        "entity_type": entity_type,
        "entity_id": entity_id,
        "summary": summary,
        "detail": detail,
        "prev_hash": prev_hash,
    }
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def append_audit_entry(
    session: Session,
    *,
    action: str,
    actor: Actor | None = None,
    entity_type: str | None = None,
    entity_id: str | None = None,
    summary: str = "",
    detail: dict[str, object] | None = None,
    now: datetime | None = None,
) -> AuditLog:
    """Append one entry to the chain. The caller owns and commits the transaction."""
    current = now or utc_now()
    last = session.scalar(select(AuditLog).order_by(AuditLog.seq.desc()).limit(1))
    prev_hash = last.entry_hash if last is not None else GENESIS_HASH
    seq = last.seq + 1 if last is not None else 1
    user_id = actor.user_id if actor is not None else None
    username = actor.username if actor is not None else None
    detail_text = _canonical_detail(detail)
    entry_hash = compute_entry_hash(
        seq=seq,
        created_at=current,
        user_id=user_id,
        username=username,
        action=action,
        entity_type=entity_type,
        entity_id=entity_id,
        summary=summary,
        detail=detail_text,
        prev_hash=prev_hash,
    )
    entry = AuditLog(
        seq=seq,
        id=new_uuid7(),
        created_at=current,
        user_id=user_id,
        username=username,
        action=action,
        entity_type=entity_type,
        entity_id=entity_id,
        summary=summary,
        detail=detail_text,
        prev_hash=prev_hash,
        entry_hash=entry_hash,
    )
    session.add(entry)
    session.flush()
    return entry


def latest_audit_hash(session: Session) -> str:
    """Return the hash of the last audit entry, or the genesis hash when empty."""
    last = session.scalar(select(AuditLog).order_by(AuditLog.seq.desc()).limit(1))
    return last.entry_hash if last is not None else GENESIS_HASH


def verify_audit_chain(session: Session) -> ChainCheck:
    """Walk every entry in sequence order and check links and hashes."""
    entries = session.scalars(select(AuditLog).order_by(AuditLog.seq)).all()
    prev_hash = GENESIS_HASH
    expected_seq = 1
    for entry in entries:
        if entry.seq != expected_seq or entry.prev_hash != prev_hash:
            return ChainCheck(
                valid=False, entries=len(entries), broken_at_seq=entry.seq, head_hash=prev_hash
            )
        expected_hash = compute_entry_hash(
            seq=entry.seq,
            created_at=to_utc(entry.created_at),
            user_id=entry.user_id,
            username=entry.username,
            action=entry.action,
            entity_type=entry.entity_type,
            entity_id=entry.entity_id,
            summary=entry.summary,
            detail=entry.detail,
            prev_hash=entry.prev_hash,
        )
        if entry.entry_hash != expected_hash:
            return ChainCheck(
                valid=False, entries=len(entries), broken_at_seq=entry.seq, head_hash=prev_hash
            )
        prev_hash = entry.entry_hash
        expected_seq += 1
    return ChainCheck(valid=True, entries=len(entries), broken_at_seq=None, head_hash=prev_hash)


def list_audit_entries(session: Session, limit: int = 50) -> list[AuditLog]:
    """Return the newest audit entries first."""
    entries = session.scalars(select(AuditLog).order_by(AuditLog.seq.desc()).limit(limit)).all()
    return list(entries)
