"""Printer service: settings, receipt building, RAW submission and print-job records.

Printing is always a separate operation from invoice creation. An invoice is
committed first; this service only reads that persisted invoice and records
each attempt in ``print_job``. ``status = "submitted"`` means Windows spooler
accepted the job. It does not prove that paper physically printed.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.audit.service import Actor
from app.common.clock import utc_now
from app.db.models import PrintJob, SaleInvoice
from app.db.transaction import immediate_transaction
from app.domain.billing import (
    get_sale_invoice,
    sale_invoice_lines,
    sale_invoice_payments,
)
from app.domain.errors import (
    DomainError,
    InvalidInputError,
    PrinterNotConfiguredError,
    PrinterOfflineError,
    PrintSubmissionError,
)
from app.domain.shop_settings import (
    DrugLicenceSettings,
    GstSettings,
    InvoiceLayoutSettings,
    PrinterSettings,
    SettingGroup,
    ShopProfileSettings,
    get_setting_group,
    update_setting_group,
)
from app.printing import escpos, receipt, spooler

MAX_COPIES = 5
MAX_ERROR_LENGTH = 300


@dataclass(frozen=True)
class PrinterHealth:
    configured: bool
    printer_name: str
    available: bool
    online: bool
    status_text: str
    pending_jobs: int
    message: str


def _short(text: str) -> str:
    return text[:MAX_ERROR_LENGTH]


def get_printer_settings(session: Session) -> PrinterSettings:
    """Read the existing printers settings group."""
    return get_setting_group(session, SettingGroup.PRINTERS)


def update_printer_settings(
    session: Session,
    changes: dict[str, Any],
    *,
    actor: Actor | None = None,
) -> PrinterSettings:
    """Merge a partial update into the existing printers settings group."""
    current = get_printer_settings(session)
    merged = current.model_dump()
    merged.update(changes)
    return update_setting_group(session, SettingGroup.PRINTERS, merged, actor=actor)


def printer_queues() -> list[spooler.PrinterQueue]:
    """Return installed Windows printer queues."""
    return spooler.list_printer_queues()


def printer_health(session: Session) -> PrinterHealth:
    """Read the configured printer and its Windows spooler status."""
    config = get_printer_settings(session)
    name = config.invoice_printer.strip()
    if not name:
        return PrinterHealth(
            configured=False,
            printer_name="",
            available=False,
            online=False,
            status_text="Not configured",
            pending_jobs=0,
            message=(
                "No invoice printer is configured. Select the printer in Settings > Printers."
            ),
        )
    try:
        status = spooler.get_printer_status(name)
    except DomainError as exc:
        return PrinterHealth(
            configured=True,
            printer_name=name,
            available=False,
            online=False,
            status_text="Unavailable",
            pending_jobs=0,
            message=str(exc),
        )
    problems = spooler.blocking_problems(status.status_flags)
    if status.online:
        message = "Printer is ready."
    else:
        detail = ", ".join(problems) or status.status_text
        message = (
            f"Printer is not ready ({detail}). Check the power, USB cable, paper roll and cover."
        )
    return PrinterHealth(
        configured=True,
        printer_name=name,
        available=status.available,
        online=status.online,
        status_text=status.status_text,
        pending_jobs=status.pending_jobs,
        message=message,
    )


def _next_attempt(session: Session, invoice_id: uuid.UUID | None) -> int:
    stmt = select(func.max(PrintJob.attempt))
    if invoice_id is None:
        stmt = stmt.where(PrintJob.invoice_id.is_(None))
    else:
        stmt = stmt.where(PrintJob.invoice_id == invoice_id)
    current = session.scalar(stmt)
    return int(current or 0) + 1


def _record_job(
    session: Session,
    *,
    invoice_id: uuid.UUID | None,
    windows_job_id: int | None,
    status: str,
    attempt: int,
    copies: int,
    error_message: str | None,
    request_key: str | None,
    actor: Actor | None,
) -> PrintJob:
    with immediate_transaction(session):
        job = PrintJob(
            invoice_id=invoice_id,
            windows_job_id=windows_job_id,
            status=status,
            attempt=attempt,
            copies=copies,
            error_message=error_message,
            request_key=request_key,
            created_by=actor.user_id if actor is not None else None,
            created_at=utc_now(),
        )
        session.add(job)
        session.flush()
    return job


def _encoder(config: PrinterSettings) -> escpos.EscPosEncoder:
    return escpos.EscPosEncoder(
        code_page=config.code_page,
        cutter_enabled=config.cutter_enabled,
        cut_mode=config.cut_mode,
        feed_lines=config.feed_lines,
    )


def _invoice_receipt_bytes(
    session: Session,
    invoice: SaleInvoice,
    config: PrinterSettings,
) -> bytes:
    lines = sale_invoice_lines(session, invoice.id)
    payments = sale_invoice_payments(session, invoice.id)
    shop: ShopProfileSettings = get_setting_group(session, SettingGroup.SHOP_PROFILE)
    gst: GstSettings = get_setting_group(session, SettingGroup.GST)
    licences: DrugLicenceSettings = get_setting_group(session, SettingGroup.DRUG_LICENCES)
    layout: InvoiceLayoutSettings = get_setting_group(session, SettingGroup.INVOICE_LAYOUT)
    receipt_lines = receipt.build_receipt(
        invoice=invoice,
        lines=lines,
        payments=payments,
        shop=shop,
        gst=gst,
        licences=licences,
        layout=layout,
        printer=config,
    )
    return _encoder(config).encode(receipt_lines)


def _submit_raw(
    session: Session,
    *,
    data: bytes,
    document_name: str,
    printer_name: str,
    copies: int,
    invoice_id: uuid.UUID | None,
    request_key: str | None,
    actor: Actor | None,
) -> PrintJob:
    attempt = _next_attempt(session, invoice_id)
    try:
        if not printer_name:
            raise PrinterNotConfiguredError(
                "No invoice printer is configured. Select the printer in Settings > Printers."
            )
        status = spooler.get_printer_status(printer_name)
        problems = spooler.blocking_problems(status.status_flags)
        if problems or not status.online:
            detail = ", ".join(problems) or status.status_text
            raise PrinterOfflineError(
                f"Printer '{printer_name}' is not ready ({detail}). "
                "Check the power, USB cable, paper and cover, then retry."
            )
        windows_job_id = spooler.submit_raw_job(printer_name, data * copies, document_name)
    except DomainError as exc:
        _record_job(
            session,
            invoice_id=invoice_id,
            windows_job_id=None,
            status="failed",
            attempt=attempt,
            copies=copies,
            error_message=_short(str(exc)),
            request_key=request_key,
            actor=actor,
        )
        raise
    except Exception as exc:
        message = _short(
            f"Windows spooler did not accept the print job: {spooler.describe_error(exc)}"
        )
        _record_job(
            session,
            invoice_id=invoice_id,
            windows_job_id=None,
            status="failed",
            attempt=attempt,
            copies=copies,
            error_message=message,
            request_key=request_key,
            actor=actor,
        )
        raise PrintSubmissionError(message) from exc
    return _record_job(
        session,
        invoice_id=invoice_id,
        windows_job_id=windows_job_id,
        status="submitted",
        attempt=attempt,
        copies=copies,
        error_message=None,
        request_key=request_key,
        actor=actor,
    )


def _existing_request_key(
    session: Session,
    invoice_id: uuid.UUID,
    request_key: str | None,
) -> PrintJob | None:
    if not request_key:
        return None
    existing = session.scalar(select(PrintJob).where(PrintJob.request_key == request_key))
    if existing is None:
        return None
    if existing.invoice_id != invoice_id:
        raise InvalidInputError("This print request key belongs to another invoice.")
    return existing


def print_invoice(
    session: Session,
    invoice_id: uuid.UUID,
    *,
    copies: int | None = None,
    request_key: str | None = None,
    actor: Actor | None = None,
) -> PrintJob:
    """Print one persisted finalised invoice on the configured Windows queue."""
    invoice = get_sale_invoice(session, invoice_id)
    if invoice.status != "finalised":
        raise InvalidInputError("Only finalised invoices can be printed.")

    existing = _existing_request_key(session, invoice_id, request_key)
    if existing is not None:
        return existing

    config = get_printer_settings(session)
    effective_copies = config.copies if copies is None else copies
    if effective_copies < 1 or effective_copies > MAX_COPIES:
        raise InvalidInputError(f"Copies must be between 1 and {MAX_COPIES}.")

    data = _invoice_receipt_bytes(session, invoice, config)
    document_name = f"Invoice {invoice.invoice_no}".strip()
    return _submit_raw(
        session,
        data=data,
        document_name=document_name,
        printer_name=config.invoice_printer.strip(),
        copies=effective_copies,
        invoice_id=invoice.id,
        request_key=request_key,
        actor=actor,
    )


def print_test(session: Session, *, actor: Actor | None = None) -> PrintJob:
    """Send a short controlled test receipt to the configured printer."""
    config = get_printer_settings(session)
    printer_name = config.invoice_printer.strip()
    lines = receipt.build_test_receipt(
        printer_name=printer_name or "(not configured)",
        width=config.chars_per_line,
        now=utc_now(),
    )
    data = _encoder(config).encode(lines)
    return _submit_raw(
        session,
        data=data,
        document_name="Medistore test receipt",
        printer_name=printer_name,
        copies=1,
        invoice_id=None,
        request_key=None,
        actor=actor,
    )


def invoice_print_jobs(
    session: Session, invoice_id: uuid.UUID
) -> list[tuple[PrintJob, str | None]]:
    """Return all print attempts for one invoice, newest first."""
    invoice = get_sale_invoice(session, invoice_id)
    jobs = session.scalars(
        select(PrintJob)
        .where(PrintJob.invoice_id == invoice_id)
        .order_by(PrintJob.created_at.desc(), PrintJob.attempt.desc())
    ).all()
    return [(job, invoice.invoice_no) for job in jobs]


def recent_print_jobs(session: Session, *, limit: int = 20) -> list[tuple[PrintJob, str | None]]:
    """Return recent print attempts for all invoices and test receipts."""
    rows = session.execute(
        select(PrintJob, SaleInvoice.invoice_no)
        .outerjoin(SaleInvoice, PrintJob.invoice_id == SaleInvoice.id)
        .order_by(PrintJob.created_at.desc(), PrintJob.attempt.desc())
        .limit(limit)
    ).all()
    return [(row[0], row[1]) for row in rows]
