"""Owner diagnostics: integrity status, row counts and setup health without personal data."""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import Settings
from app.db.models import (
    Batch,
    CashShift,
    Customer,
    Product,
    PurchaseInvoice,
    Role,
    SaleInvoice,
    StockCount,
    Supplier,
    User,
)
from app.domain.backups import BackupInfo, list_backups
from app.jobs.service import IntegrityReport, run_integrity_check
from app.licensing.state import LicensingStatus, local_status


@dataclass(frozen=True)
class Diagnostics:
    app_version: str
    schema_revision: str
    database_size_bytes: int
    integrity: IntegrityReport
    counts: dict[str, int]
    licence: LicensingStatus
    latest_backup: BackupInfo | None
    backup_count: int


def _count(session: Session, model: type[object]) -> int:
    return int(session.scalar(select(func.count()).select_from(model)) or 0)


def build_diagnostics(session: Session, settings: Settings) -> Diagnostics:
    """Build a non-personal health summary for the owner."""
    revision = str(
        session.connection().exec_driver_sql("SELECT version_num FROM alembic_version").scalar()
        or ""
    )
    counts = {
        "users": _count(session, User),
        "roles": _count(session, Role),
        "products": _count(session, Product),
        "batches": _count(session, Batch),
        "suppliers": _count(session, Supplier),
        "purchase_invoices": _count(session, PurchaseInvoice),
        "customers": _count(session, Customer),
        "sale_invoices": _count(session, SaleInvoice),
        "cash_shifts": _count(session, CashShift),
        "stock_counts": _count(session, StockCount),
    }
    backups = list_backups(settings)
    size = settings.database_path.stat().st_size if settings.database_path.exists() else 0
    return Diagnostics(
        app_version=settings.app_version,
        schema_revision=revision,
        database_size_bytes=size,
        integrity=run_integrity_check(session),
        counts=counts,
        licence=local_status(session, settings.trial_days, settings=settings),
        latest_backup=backups[0] if backups else None,
        backup_count=len(backups),
    )
