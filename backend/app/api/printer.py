"""Printer endpoints: queues, status, settings, test print and invoice printing."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query

from app.api.deps import CurrentUser, DbSession, require_permission
from app.db.models import PrintJob
from app.domain.auth import AuthContext
from app.domain.billing import get_sale_invoice
from app.domain.permissions import PERM_ADMINISTER, PERM_BILL_SALES
from app.domain.shop_settings import PrinterSettings
from app.printing import service
from app.printing.schemas import (
    InvoicePrintRequest,
    PrinterQueueOut,
    PrinterSettingsUpdate,
    PrinterStatusOut,
    PrintJobOut,
)

router = APIRouter(prefix="/printer", tags=["printer"])
sales_router = APIRouter(prefix="/sales", tags=["sales"])

AdminUser = Annotated[AuthContext, Depends(require_permission(PERM_ADMINISTER))]
BillUser = Annotated[AuthContext, Depends(require_permission(PERM_BILL_SALES))]


def _job_out(job: PrintJob, invoice_no: str | None) -> PrintJobOut:
    return PrintJobOut(
        id=job.id,
        invoice_id=job.invoice_id,
        invoice_no=invoice_no,
        windows_job_id=job.windows_job_id,
        status="submitted" if job.status == "submitted" else "failed",
        attempt=job.attempt,
        copies=job.copies,
        error_message=job.error_message,
        created_at=job.created_at,
    )


@router.get("/queues", response_model=list[PrinterQueueOut])
def list_printer_queues_endpoint(_user: AdminUser) -> list[PrinterQueueOut]:
    return [
        PrinterQueueOut(
            name=queue.name,
            port_name=queue.port_name,
            status_flags=queue.status_flags,
            status_text=queue.status_text,
            is_default=queue.is_default,
        )
        for queue in service.printer_queues()
    ]


@router.get("/settings", response_model=PrinterSettings)
def get_printer_settings_endpoint(_user: CurrentUser, session: DbSession) -> PrinterSettings:
    return service.get_printer_settings(session)


@router.put("/settings", response_model=PrinterSettings)
def update_printer_settings_endpoint(
    payload: PrinterSettingsUpdate,
    admin: AdminUser,
    session: DbSession,
) -> PrinterSettings:
    return service.update_printer_settings(
        session,
        payload.model_dump(exclude_unset=True),
        actor=admin.actor,
    )


@router.get("/status", response_model=PrinterStatusOut)
def printer_status_endpoint(_user: CurrentUser, session: DbSession) -> PrinterStatusOut:
    health = service.printer_health(session)
    return PrinterStatusOut(
        configured=health.configured,
        printer_name=health.printer_name,
        available=health.available,
        online=health.online,
        status_text=health.status_text,
        pending_jobs=health.pending_jobs,
        message=health.message,
    )


@router.post("/test", response_model=PrintJobOut)
def test_print_endpoint(admin: AdminUser, session: DbSession) -> PrintJobOut:
    job = service.print_test(session, actor=admin.actor)
    return _job_out(job, None)


@router.get("/jobs", response_model=list[PrintJobOut])
def list_print_jobs_endpoint(
    _user: AdminUser,
    session: DbSession,
    limit: int = Query(default=20, ge=1, le=100),
) -> list[PrintJobOut]:
    return [
        _job_out(job, invoice_no)
        for job, invoice_no in service.recent_print_jobs(session, limit=limit)
    ]


@sales_router.post("/invoices/{invoice_id}/print", response_model=PrintJobOut)
def print_invoice_endpoint(
    invoice_id: uuid.UUID,
    user: BillUser,
    session: DbSession,
    payload: InvoicePrintRequest | None = None,
) -> PrintJobOut:
    request = payload or InvoicePrintRequest()
    job = service.print_invoice(
        session,
        invoice_id,
        copies=request.copies,
        request_key=request.request_key,
        actor=user.actor,
    )
    invoice = get_sale_invoice(session, invoice_id)
    return _job_out(job, invoice.invoice_no)


@sales_router.get("/invoices/{invoice_id}/print-jobs", response_model=list[PrintJobOut])
def invoice_print_jobs_endpoint(
    invoice_id: uuid.UUID,
    _user: CurrentUser,
    session: DbSession,
) -> list[PrintJobOut]:
    return [
        _job_out(job, invoice_no)
        for job, invoice_no in service.invoice_print_jobs(session, invoice_id)
    ]
