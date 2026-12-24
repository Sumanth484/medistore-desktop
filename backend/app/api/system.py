"""Licence, update verification, diagnostics and job endpoints."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Request

from app.api.backups import backup_out
from app.api.backups_schemas import (
    DiagnosticsOut,
    IntegrityOut,
    JobRunOut,
    JobRunRequest,
    LicenceActivateRequest,
    LicenceBootstrapOut,
    LicenceOut,
    LicenceStatusOut,
    UpdateOut,
    UpdateVerifyRequest,
)
from app.api.deps import CurrentUser, DbSession, require_permission
from app.audit.service import ACTION_LICENCE_ACTIVATED, ACTION_UPDATE_VERIFIED, append_audit_entry
from app.config import Settings
from app.db.transaction import immediate_transaction
from app.domain.auth import AuthContext
from app.domain.diagnostics import build_diagnostics
from app.domain.errors import InvalidInputError
from app.domain.licence import LicenceStatus
from app.domain.permissions import PERM_ADMINISTER
from app.domain.updates import verify_update_package
from app.jobs.service import IntegrityReport, run_integrity_check, run_scheduled_jobs
from app.licensing.certificates import CertificateError, verify_certificates
from app.licensing.client import LicensingNetworkError, revalidate
from app.licensing.client import activate as activate_online
from app.licensing.identity import (
    DamagedIdentityError,
    create_identity,
    fingerprint_hash,
    load_or_create_identity,
)
from app.licensing.state import (
    DEVICE_CERT_KEY,
    LAST_VALIDATION_KEY,
    LICENCE_CERT_KEY,
    LicensingStatus,
    local_status,
    set_setting,
)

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


def _licence_status_out(item: LicensingStatus) -> LicenceStatusOut:
    return LicenceStatusOut(
        state=item.state,
        read_only=item.read_only,
        message=item.message,
        licence_id=item.licence_id,
        expires_at=item.expires_at,
        trial_ends_at=item.trial_ends_at,
        last_validation_at=item.last_validation_at,
    )


@router.get("/licence/bootstrap", response_model=LicenceBootstrapOut)
def licence_bootstrap(request: Request, session: DbSession) -> LicenceBootstrapOut:
    settings = _settings(request)
    status_value = local_status(session, settings.trial_days, settings=settings)
    trial_status_value = status_value
    if status_value.state not in {"trial", "trial_expired"}:
        trial_status_value = status_value
    device_id: str | None = None
    try:
        device_id = load_or_create_identity(settings.data_dir)[0]
    except DamagedIdentityError:
        try:
            from app.licensing.identity import DEVICE_ID_FILENAME
            device_id_path = settings.data_dir / DEVICE_ID_FILENAME
            if device_id_path.exists():
                device_id = device_id_path.read_text(encoding="ascii").strip()
        except (OSError, ValueError):
            pass
    return LicenceBootstrapOut(
        state=status_value.state,
        read_only=status_value.read_only,
        message=status_value.message,
        device_id=device_id,
        fingerprint_hint=fingerprint_hash()[:16],
        trial_ends_at=trial_status_value.trial_ends_at,
    )


@router.get("/licence", response_model=LicenceStatusOut)
def get_licence_endpoint(
    _user: CurrentUser,
    request: Request,
    session: DbSession,
) -> LicenceStatusOut:
    settings = _settings(request)
    return _licence_status_out(local_status(session, settings.trial_days, settings=settings))


@router.post("/licence/activate", response_model=LicenceStatusOut)
def activate_licence_endpoint(
    payload: LicenceActivateRequest,
    request: Request,
    session: DbSession,
) -> LicenceStatusOut:
    settings = _settings(request)
    try:
        try:
            device_id, private_key = load_or_create_identity(settings.data_dir)
        except DamagedIdentityError:
            device_id, private_key = create_identity(settings.data_dir)
        result = activate_online(
            settings.licensing_server_url,
            payload.licence_key,
            device_id,
            private_key,
            development=settings.licensing_development,
        )
        verify_certificates(
            result.licence_certificate,
            result.device_certificate,
            settings=settings,
            device_id=device_id,
            fingerprint_hash=fingerprint_hash(),
        )
        set_setting(session, LICENCE_CERT_KEY, result.licence_certificate)
        set_setting(session, DEVICE_CERT_KEY, result.device_certificate)
        set_setting(session, LAST_VALIDATION_KEY, datetime.now(UTC).isoformat())
        session.commit()
        append_audit_entry(
            session,
            action=ACTION_LICENCE_ACTIVATED,
            actor=None,
            entity_type="licence",
            entity_id=result.status,
            summary="Activated machine-bound licence",
            detail={"device_id": device_id},
        )
        session.commit()
    except (DamagedIdentityError, CertificateError) as exc:
        raise InvalidInputError(str(exc)) from exc
    except LicensingNetworkError as exc:
        raise InvalidInputError(str(exc)) from exc
    status_value = local_status(session, settings.trial_days, settings=settings)
    request.app.state.licensing_status = status_value
    return _licence_status_out(status_value)


@router.post("/licence/activate-owner", response_model=LicenceStatusOut)
def activate_owner_licence_endpoint(
    payload: LicenceActivateRequest,
    _owner: AdminUser,
    request: Request,
    session: DbSession,
) -> LicenceStatusOut:
    return activate_licence_endpoint(payload, request, session)


@router.post("/licence/revalidate", response_model=LicenceStatusOut)
def revalidate_licence_endpoint(
    _user: CurrentUser,
    request: Request,
    session: DbSession,
) -> LicenceStatusOut:
    settings = _settings(request)
    try:
        device_id, private_key = load_or_create_identity(settings.data_dir)
        result = revalidate(
            settings.licensing_server_url,
            device_id,
            private_key,
            development=settings.licensing_development,
        )
        licence_certificate = result.get("licence_certificate")
        device_certificate = result.get("device_certificate")
        if not isinstance(licence_certificate, str) or not isinstance(device_certificate, str):
            raise LicensingNetworkError("Licensing server returned incomplete certificates.")
        verify_certificates(
            licence_certificate,
            device_certificate,
            settings=settings,
            device_id=device_id,
            fingerprint_hash=fingerprint_hash(),
        )
        set_setting(session, LICENCE_CERT_KEY, licence_certificate)
        set_setting(session, DEVICE_CERT_KEY, device_certificate)
        set_setting(session, LAST_VALIDATION_KEY, datetime.now(UTC).isoformat())
        session.commit()
    except (DamagedIdentityError, CertificateError) as exc:
        raise InvalidInputError(str(exc)) from exc
    except LicensingNetworkError as exc:
        raise InvalidInputError(str(exc)) from exc
    status_value = local_status(session, settings.trial_days, settings=settings)
    request.app.state.licensing_status = status_value
    return _licence_status_out(status_value)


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
        licence=_licence_status_out(result.licence),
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
