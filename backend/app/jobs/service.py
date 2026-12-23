"""Background job actions: integrity check, session cleanup and daily backup."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import Engine, func, select, update
from sqlalchemy.orm import Session

from app.audit.service import verify_audit_chain
from app.common.clock import utc_now
from app.config import Settings
from app.db.models import Batch, StockLedger, UserSession
from app.db.transaction import immediate_transaction

logger = logging.getLogger("medistore")


@dataclass(frozen=True)
class IntegrityReport:
    database_ok: bool
    stock_ok: bool
    mismatched_batches: list[str]
    audit_ok: bool
    audit_entries: int
    audit_head_hash: str
    checked_at: datetime

    @property
    def ok(self) -> bool:
        return self.database_ok and self.stock_ok and self.audit_ok


def run_integrity_check(session: Session, now: datetime | None = None) -> IntegrityReport:
    """Check database integrity, batch balance against the ledger and the audit chain."""
    current = now or utc_now()
    connection = session.connection()
    rows = connection.exec_driver_sql("PRAGMA integrity_check").all()
    database_ok = len(rows) == 1 and str(rows[0][0]).lower() == "ok"
    ledger_totals = (
        select(
            StockLedger.batch_id.label("batch_id"),
            func.coalesce(func.sum(StockLedger.quantity_delta), 0).label("total"),
        )
        .group_by(StockLedger.batch_id)
        .subquery()
    )
    mismatches = session.execute(
        select(Batch.batch_no, Batch.qty_on_hand, func.coalesce(ledger_totals.c.total, 0))
        .outerjoin(ledger_totals, ledger_totals.c.batch_id == Batch.id)
        .order_by(Batch.batch_no, Batch.id)
    ).all()
    bad = [
        f"{batch_no}: on hand {qty_on_hand}, ledger {total}"
        for batch_no, qty_on_hand, total in mismatches
        if int(qty_on_hand) != int(total)
    ]
    chain = verify_audit_chain(session)
    return IntegrityReport(
        database_ok=database_ok,
        stock_ok=not bad,
        mismatched_batches=bad,
        audit_ok=chain.valid,
        audit_entries=chain.entries,
        audit_head_hash=chain.head_hash,
        checked_at=current,
    )


def cleanup_expired_sessions(session: Session, now: datetime | None = None) -> int:
    """Revoke sessions that are past their expiry time and return the count."""
    current = now or utc_now()
    with immediate_transaction(session):
        expired = session.scalars(
            select(UserSession.id).where(
                UserSession.revoked_at.is_(None), UserSession.expires_at < current
            )
        ).all()
        if expired:
            session.execute(
                update(UserSession).where(UserSession.id.in_(expired)).values(revoked_at=current)
            )
        return len(expired)


def run_scheduled_jobs(
    settings: Settings,
    engine: Engine,
    *,
    run_backup: bool = True,
    now: datetime | None = None,
) -> dict[str, object]:
    """Run one scheduled job pass. Safe to call from the scheduler or from tests."""
    current = now or utc_now()
    summary: dict[str, object] = {"ran_at": current.isoformat()}
    with Session(engine) as session:
        report = run_integrity_check(session, current)
        summary["integrity_ok"] = report.ok
        if not report.ok:
            logger.warning(
                "Integrity check failed: database=%s stock=%s audit=%s",
                report.database_ok,
                report.stock_ok,
                report.audit_ok,
            )
        revoked = cleanup_expired_sessions(session, current)
        summary["sessions_revoked"] = revoked
    if run_backup:
        from app.domain.backups import create_system_backup

        try:
            backup = create_system_backup(settings)
        except Exception as exc:
            logger.warning("Scheduled backup failed: %s", exc)
            summary["backup"] = None
        else:
            summary["backup"] = backup.file_name
            logger.info("Scheduled backup written: %s", backup.file_name)
    return summary
