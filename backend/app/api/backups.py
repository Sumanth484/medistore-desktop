"""Owner-only backup endpoints: create, list, verify, restore and delete."""

from __future__ import annotations

from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response, status

from app.api.backups_schemas import (
    BackupCreateRequest,
    BackupOut,
    BackupPassphraseOut,
    BackupRestoreOut,
    BackupRestoreRequest,
    BackupVerifyOut,
    BackupVerifyRequest,
)
from app.api.deps import DbSession, require_permission
from app.config import Settings
from app.domain.auth import AuthContext
from app.domain.backups import (
    BackupInfo,
    create_backup,
    current_schema_revision,
    delete_backup,
    list_backups,
    resolve_backup_file,
    restore_backup_path,
    system_passphrase,
    verify_backup_file,
)
from app.domain.errors import InvalidInputError
from app.domain.permissions import PERM_ADMINISTER

router = APIRouter(prefix="/backups", tags=["backups"])

AdminUser = Annotated[AuthContext, Depends(require_permission(PERM_ADMINISTER))]


def backup_out(info: BackupInfo) -> BackupOut:
    return BackupOut(
        file_name=info.file_name,
        created_at=info.created_at,
        size_bytes=info.size_bytes,
        app_version=info.app_version,
        schema_revision=info.schema_revision,
        label=info.label,
        sha256=info.sha256,
        last_audit_hash=info.last_audit_hash,
        last_audit_seq=info.last_audit_seq,
        last_sale_invoice_no=info.last_sale_invoice_no,
        stock_value_paise=info.stock_value_paise,
        copied_to=info.copied_to,
    )


def _settings(request: Request) -> Settings:
    resolved: Settings = request.app.state.settings
    return resolved


def _resolve_source(settings: Settings, file_name: str | None, path: str | None) -> Path:
    if path is not None and path.strip():
        candidate = Path(path.strip())
        if not candidate.is_file():
            raise InvalidInputError("Backup file not found at that path.")
        return candidate
    if file_name is not None and file_name.strip():
        return resolve_backup_file(settings, file_name.strip())
    raise InvalidInputError("Give a backup file name or a file path.")


@router.get("", response_model=list[BackupOut])
def list_backups_endpoint(_admin: AdminUser, request: Request) -> list[BackupOut]:
    return [backup_out(info) for info in list_backups(_settings(request))]


@router.post("", response_model=BackupOut, status_code=status.HTTP_201_CREATED)
def create_backup_endpoint(
    payload: BackupCreateRequest, admin: AdminUser, request: Request
) -> BackupOut:
    info = create_backup(
        _settings(request),
        passphrase=payload.passphrase,
        label="manual",
        actor=admin.actor,
    )
    return backup_out(info)


@router.get("/passphrase", response_model=BackupPassphraseOut)
def system_passphrase_endpoint(_admin: AdminUser, request: Request) -> BackupPassphraseOut:
    return BackupPassphraseOut(passphrase=system_passphrase(_settings(request)))


@router.post("/verify", response_model=BackupVerifyOut)
def verify_backup_endpoint(
    payload: BackupVerifyRequest, _admin: AdminUser, request: Request
) -> BackupVerifyOut:
    settings = _settings(request)
    source = _resolve_source(settings, payload.file_name, payload.path)
    revision = verify_backup_file(source, payload.passphrase, current_schema_revision(settings))
    return BackupVerifyOut(file_name=source.name, schema_revision=revision)


@router.post("/restore", response_model=BackupRestoreOut)
def restore_backup_endpoint(
    payload: BackupRestoreRequest,
    admin: AdminUser,
    request: Request,
    session: DbSession,
) -> BackupRestoreOut:
    settings = _settings(request)
    source = _resolve_source(settings, payload.file_name, payload.path)
    expected = current_schema_revision(settings)
    verify_backup_file(source, payload.passphrase, expected)
    session.close()
    engine = request.app.state.engine
    engine.dispose()
    result = restore_backup_path(settings, source, payload.passphrase, actor=admin.actor)
    return BackupRestoreOut(
        file_name=result.info.file_name,
        schema_revision=result.info.schema_revision,
        safety_copy=result.safety_copy,
        message="Database restored. Reload the window to see the restored data.",
    )


@router.delete("/{file_name}", status_code=status.HTTP_204_NO_CONTENT)
def delete_backup_endpoint(file_name: str, admin: AdminUser, request: Request) -> Response:
    delete_backup(_settings(request), file_name, actor=admin.actor)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
