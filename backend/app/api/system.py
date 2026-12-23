"""Licence, update verification, diagnostics and job endpoints."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Request

from app.api.backups import backup_out
from app.api.backups_schemas import (
    DiagnosticsOut,
    IntegrityOut,
    JobRunOut,
    JobRunRequest,
    LicenceActivateRequest,
    LicenceOut,
    UpdateOut,
    UpdateVerifyRequest,
)
from app.api.deps import CurrentUser, DbSession, require_permission
from app.audit.service import ACTION_UPDATE_VERIFIED, append_audit_entry
from app.config import Settings
from app.db.transaction import immediate_transaction
from app.domain.auth import AuthContext
from app.domain.diagnostics import build_diagnostics
from app.domain.licence import LicenceStatus, activate_licence, licence_status
from app.domain.permissions import PERM_ADMINISTER
from app.domain.updates import verify_update_package
from app.jobs.service import IntegrityReport, run_integrity_check, run_scheduled_jobs

router = APIRouter(tags=["system"])

AdminUser = Annotated[AuthContext, Depends(require_permission(PERM_ADMINISTER))]


def _settings(request: Request) -> Settings:
    resolved: Settings = request.app.state.settings
    return resolved


def licence_out(item: LicenceStatus) -> LicenceOut:
    return LicenceOut(
        status=item.status,
        activated=item.activated,
        message=item.message,
        licence_id=item.licence_id,
        licensee=item.licensee,
        issued_at=item.issued_at,
        expires_at=item.expires_at,
        days_left=item.days_left,
        features=item.features,
        machine_code=item.machine_code,
        trial_ends_at=item.trial_ends_at,
        trial_days_left=item.trial_days_left,
    )


def integrity_out(report: IntegrityReport) -> IntegrityOut:
    return IntegrityOut(
        ok=report.ok,
        database_ok=report.database_ok,
        stock_ok=report.stock_ok,
        mismatched_batches=report.mismatched_batches,
        audit_ok=report.audit_ok,
        audit_entries=report.audit_entries,
        audit_head_hash=report.audit_head_hash,
        checked_at=report.checked_at,
    )


@router.get("/licence", response_model=LicenceOut)
def get_licence_endpoint(_user: CurrentUser, request: Request, session: DbSession) -> LicenceOut:
    return licence_out(licence_status(session, _settings(request)))


@router.post("/licence/activate", response_model=LicenceOut)
def activate_licence_endpoint(
    payload: LicenceActivateRequest, admin: AdminUser, request: Request, session: DbSession
) -> LicenceOut:
    status_value = activate_licence(
        session, _settings(request), payload.licence_key, actor=admin.actor
    )
    return licence_out(status_value)


@router.post("/updates/verify", response_model=UpdateOut)
def verify_update_endpoint(
    payload: UpdateVerifyRequest, admin: AdminUser, request: Request, session: DbSession
) -> UpdateOut:
    info = verify_update_package(_settings(request), payload.package)
    with immediate_transaction(session):
        append_audit_entry(
            session,
            action=ACTION_UPDATE_VERIFIED,
            actor=admin.actor,
            entity_type="update",
            entity_id=info.version,
            summary=f"Verified update package {info.version}",
            detail={"version": info.version, "is_newer": info.is_newer},
        )
    return UpdateOut(
        version=info.version,
        released_at=info.released_at,
        notes=info.notes,
        sha256=info.sha256,
        url=info.url,
        current_version=info.current_version,
        is_newer=info.is_newer,
    )


@router.get("/system/integrity", response_model=IntegrityOut)
def integrity_endpoint(_admin: AdminUser, session: DbSession) -> IntegrityOut:
    return integrity_out(run_integrity_check(session))


@router.get("/system/diagnostics", response_model=DiagnosticsOut)
def diagnostics_endpoint(_admin: AdminUser, request: Request, session: DbSession) -> DiagnosticsOut:
    result = build_diagnostics(session, _settings(request))
    return DiagnosticsOut(
        app_version=result.app_version,
        schema_revision=result.schema_revision,
        database_size_bytes=result.database_size_bytes,
        integrity=integrity_out(result.integrity),
        counts=result.counts,
        licence=licence_out(result.licence),
        latest_backup=backup_out(result.latest_backup) if result.latest_backup else None,
        backup_count=result.backup_count,
    )


@router.post("/jobs/run", response_model=JobRunOut)
def run_jobs_endpoint(payload: JobRunRequest, _admin: AdminUser, request: Request) -> JobRunOut:
    engine = request.app.state.engine
    summary = run_scheduled_jobs(_settings(request), engine, run_backup=payload.run_backup)
    backup_name = summary.get("backup")
    revoked_value = summary.get("sessions_revoked")
    revoked = revoked_value if isinstance(revoked_value, int) else 0
    return JobRunOut(
        ran_at=str(summary.get("ran_at", "")),
        integrity_ok=bool(summary.get("integrity_ok", False)),
        sessions_revoked=revoked,
        backup=str(backup_name) if backup_name is not None else None,
    )
