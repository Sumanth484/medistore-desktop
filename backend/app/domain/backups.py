"""Encrypted database backups, verification and restore.

A backup is a standalone SQLCipher file encrypted with a passphrase chosen by
the owner (or the app-managed system passphrase for scheduled backups). Each
backup has a small JSON sidecar with non-personal details for listing.

Restore checks the passphrase, integrity and schema revision first. It then
keeps a safety copy of the live database, writes the restored copy with the
app key and adds an audit entry.
"""

from __future__ import annotations

import base64
import contextlib
import hashlib
import json
import logging
import os
import re
import secrets
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.audit.service import (
    ACTION_BACKUP_CREATED,
    ACTION_BACKUP_DELETED,
    ACTION_BACKUP_RESTORED,
    Actor,
    append_audit_entry,
    latest_audit_hash,
)
from app.common.clock import utc_now
from app.config import Settings
from app.db.engine import create_db_engine
from app.db.keys import FILE_HEADER, load_or_create_key, protect_key, unprotect_key
from app.db.models import AuditLog, Batch, SaleInvoice
from app.db.snapshot import (
    SnapshotError,
    check_integrity,
    read_schema_revision,
    snapshot_database,
)
from app.db.transaction import immediate_transaction
from app.domain.errors import InvalidInputError, NotFoundError
from app.domain.shop_settings import SettingGroup, get_setting_group

logger = logging.getLogger("medistore")

MIN_PASSPHRASE_LENGTH = 8
MAX_BACKUPS_KEPT = 30
BACKUP_SUFFIX = ".mdb"
_BACKUP_NAME = re.compile(r"^medistore-\d{8}-\d{6}(?:-\d+)?\.mdb$")
_SYSTEM_KEY_FILE = "backup.key"


@dataclass(frozen=True)
class BackupInfo:
    file_name: str
    created_at: datetime
    size_bytes: int
    app_version: str
    schema_revision: str
    label: str
    sha256: str
    last_audit_hash: str
    last_audit_seq: int
    last_sale_invoice_no: str | None
    stock_value_paise: int
    copied_to: list[str]


def backup_dir(settings: Settings) -> Path:
    return settings.data_dir / "backups"


def _sidecar_path(backup_path: Path) -> Path:
    return backup_path.with_suffix(backup_path.suffix + ".json")


def system_passphrase(settings: Settings) -> str:
    """Return the app-managed backup passphrase, creating it on first use."""
    settings.data_dir.mkdir(parents=True, exist_ok=True)
    path = settings.data_dir / _SYSTEM_KEY_FILE
    if path.exists():
        lines = path.read_text(encoding="ascii").splitlines()
        if len(lines) == 2 and lines[0].strip() == FILE_HEADER:
            raw = unprotect_key(base64.b64decode(lines[1].strip(), validate=True))
            return raw.decode("ascii")
    passphrase = secrets.token_urlsafe(18)
    blob = base64.b64encode(protect_key(passphrase.encode("ascii"))).decode("ascii")
    path.write_text(f"{FILE_HEADER}\n{blob}\n", encoding="ascii")
    return passphrase


def _validate_passphrase(passphrase: str) -> str:
    if len(passphrase) < MIN_PASSPHRASE_LENGTH:
        raise InvalidInputError(
            f"Backup passphrase must have at least {MIN_PASSPHRASE_LENGTH} characters."
        )
    return passphrase


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _collect_stats(settings: Settings) -> tuple[str, int, str | None, int, str]:
    """Read last audit hash, last invoice number, stock value and schema revision."""
    engine = create_db_engine(settings)
    try:
        with Session(engine) as session:
            revision = str(
                session.connection()
                .exec_driver_sql("SELECT version_num FROM alembic_version")
                .scalar()
                or ""
            )
            last_hash = latest_audit_hash(session)
            last_seq = int(session.scalar(select(func.max(AuditLog.seq))) or 0)
            invoice = session.scalar(
                select(SaleInvoice.invoice_no)
                .where(SaleInvoice.status == "finalised", SaleInvoice.invoice_no.is_not(None))
                .order_by(SaleInvoice.finalised_at.desc(), SaleInvoice.id.desc())
                .limit(1)
            )
            stock_value = int(
                session.scalar(
                    select(
                        func.coalesce(func.sum(Batch.qty_on_hand * Batch.purchase_rate_paise), 0)
                    )
                )
                or 0
            )
            return last_hash, last_seq, invoice, stock_value, revision
    finally:
        engine.dispose()


def _write_sidecar(path: Path, info: BackupInfo) -> None:
    payload = {
        "file_name": info.file_name,
        "created_at": info.created_at.isoformat(),
        "app_version": info.app_version,
        "schema_revision": info.schema_revision,
        "label": info.label,
        "sha256": info.sha256,
        "last_audit_hash": info.last_audit_hash,
        "last_audit_seq": info.last_audit_seq,
        "last_sale_invoice_no": info.last_sale_invoice_no,
        "stock_value_paise": info.stock_value_paise,
    }
    _sidecar_path(path).write_text(json.dumps(payload, indent=2), encoding="utf-8")


def _info_from_sidecar(path: Path) -> BackupInfo:
    size = path.stat().st_size
    sidecar = _sidecar_path(path)
    if sidecar.exists():
        try:
            data = json.loads(sidecar.read_text(encoding="utf-8"))
            return BackupInfo(
                file_name=path.name,
                created_at=datetime.fromisoformat(str(data["created_at"])),
                size_bytes=size,
                app_version=str(data.get("app_version", "")),
                schema_revision=str(data.get("schema_revision", "")),
                label=str(data.get("label", "")),
                sha256=str(data.get("sha256", "")),
                last_audit_hash=str(data.get("last_audit_hash", "")),
                last_audit_seq=int(data.get("last_audit_seq", 0)),
                last_sale_invoice_no=data.get("last_sale_invoice_no"),
                stock_value_paise=int(data.get("stock_value_paise", 0)),
                copied_to=[],
            )
        except (ValueError, KeyError, TypeError):
            pass
    modified = datetime.fromtimestamp(path.stat().st_mtime, tz=utc_now().tzinfo)
    return BackupInfo(
        file_name=path.name,
        created_at=modified,
        size_bytes=size,
        app_version="",
        schema_revision="",
        label="",
        sha256=_sha256(path),
        last_audit_hash="",
        last_audit_seq=0,
        last_sale_invoice_no=None,
        stock_value_paise=0,
        copied_to=[],
    )


def _copy_to_targets(settings: Settings, source: Path) -> list[str]:
    with Session(create_db_engine(settings)) as session:
        targets = get_setting_group(session, SettingGroup.BACKUP_TARGETS)
    copied: list[str] = []
    for folder in (targets.local_folder, targets.usb_folder):
        if not folder.strip():
            continue
        try:
            target_dir = Path(folder.strip())
            target_dir.mkdir(parents=True, exist_ok=True)
            destination = target_dir / source.name
            destination.write_bytes(source.read_bytes())
            copied.append(str(destination))
        except OSError as exc:
            logger.warning("Cannot copy backup to target folder: %s", exc)
    return copied


def _prune_backups(settings: Settings) -> None:
    folder = backup_dir(settings)
    files = sorted(
        (item for item in folder.glob("medistore-*.mdb") if _BACKUP_NAME.match(item.name)),
        key=lambda item: item.name,
    )
    for old in files[: max(len(files) - MAX_BACKUPS_KEPT, 0)]:
        try:
            old.unlink()
            sidecar = _sidecar_path(old)
            if sidecar.exists():
                sidecar.unlink()
        except OSError:
            pass


def create_backup(
    settings: Settings,
    *,
    passphrase: str | None = None,
    label: str = "manual",
    actor: Actor | None = None,
) -> BackupInfo:
    """Write an encrypted backup and add a non-personal manifest sidecar."""
    chosen = _validate_passphrase(
        passphrase if passphrase is not None else system_passphrase(settings)
    )
    if not settings.database_path.exists():
        raise InvalidInputError("There is no database to back up yet.")
    folder = backup_dir(settings)
    folder.mkdir(parents=True, exist_ok=True)
    now = utc_now()
    base_name = f"medistore-{now:%Y%m%d-%H%M%S}"
    destination = folder / f"{base_name}{BACKUP_SUFFIX}"
    counter = 1
    while destination.exists():
        destination = folder / f"{base_name}-{counter}{BACKUP_SUFFIX}"
        counter += 1
    key = load_or_create_key(settings.data_dir, settings.key_filename)
    try:
        snapshot_database(
            settings.database_path,
            destination,
            source_key=key,
            dest_passphrase=chosen,
        )
        if not check_integrity(destination, passphrase=chosen):
            raise InvalidInputError("Backup integrity check failed.")
        revision = read_schema_revision(destination, passphrase=chosen) or ""
    except SnapshotError as exc:
        if destination.exists():
            destination.unlink()
        raise InvalidInputError(str(exc)) from exc
    last_hash, last_seq, invoice_no, stock_value, db_revision = _collect_stats(settings)
    info = BackupInfo(
        file_name=destination.name,
        created_at=now,
        size_bytes=destination.stat().st_size,
        app_version=settings.app_version,
        schema_revision=revision or db_revision,
        label=label,
        sha256=_sha256(destination),
        last_audit_hash=last_hash,
        last_audit_seq=last_seq,
        last_sale_invoice_no=invoice_no,
        stock_value_paise=stock_value,
        copied_to=_copy_to_targets(settings, destination),
    )
    _write_sidecar(destination, info)
    engine = create_db_engine(settings)
    try:
        with Session(engine) as session, immediate_transaction(session):
            append_audit_entry(
                session,
                action=ACTION_BACKUP_CREATED,
                actor=actor,
                entity_type="backup",
                entity_id=destination.name,
                summary=f"Created backup {destination.name}",
                detail={
                    "file_name": destination.name,
                    "label": label,
                    "size_bytes": info.size_bytes,
                    "schema_revision": info.schema_revision,
                    "sha256": info.sha256,
                },
            )
    finally:
        engine.dispose()
    _prune_backups(settings)
    return info


def create_system_backup(settings: Settings) -> BackupInfo:
    """Create a scheduled backup with the app-managed passphrase."""
    return create_backup(settings, passphrase=system_passphrase(settings), label="scheduled")


def list_backups(settings: Settings) -> list[BackupInfo]:
    folder = backup_dir(settings)
    if not folder.is_dir():
        return []
    files = [item for item in folder.glob("medistore-*.mdb") if _BACKUP_NAME.match(item.name)]
    infos = [_info_from_sidecar(item) for item in files]
    infos.sort(key=lambda info: info.created_at, reverse=True)
    return infos


def resolve_backup_file(settings: Settings, file_name: str) -> Path:
    """Return the path of one backup in the backup folder; reject other names."""
    if not _BACKUP_NAME.match(file_name):
        raise InvalidInputError("Backup file name is not valid.")
    path = backup_dir(settings) / file_name
    if not path.is_file():
        raise NotFoundError("Backup file not found.")
    return path


def current_schema_revision(settings: Settings) -> str:
    key = load_or_create_key(settings.data_dir, settings.key_filename)
    revision = read_schema_revision(settings.database_path, key=key)
    return revision or ""


def verify_backup_file(path: Path, passphrase: str, expected_revision: str | None) -> str:
    """Check passphrase, integrity and schema revision. Return the revision."""
    if not path.is_file():
        raise NotFoundError("Backup file not found.")
    try:
        integral = check_integrity(path, passphrase=passphrase)
        revision = read_schema_revision(path, passphrase=passphrase)
    except SnapshotError as exc:
        raise InvalidInputError("Backup passphrase is wrong or the file is damaged.") from exc
    if not integral:
        raise InvalidInputError("Backup integrity check failed.")
    if revision is None:
        raise InvalidInputError("This file is not a Medistore backup.")
    if expected_revision is not None and revision != expected_revision:
        raise InvalidInputError(
            f"Backup schema revision {revision} does not match this app revision "
            f"{expected_revision}."
        )
    return revision


@dataclass(frozen=True)
class RestoreResult:
    info: BackupInfo
    safety_copy: str


def restore_backup_path(
    settings: Settings,
    source_path: Path,
    passphrase: str,
    actor: Actor | None = None,
) -> RestoreResult:
    """Restore a verified backup over the live database.

    Call only after the API engine is disposed. A safety copy of the live
    database stays in the backup folder as safety-before-restore-*.mdb.
    """
    expected = current_schema_revision(settings)
    revision = verify_backup_file(source_path, passphrase, expected)
    key = load_or_create_key(settings.data_dir, settings.key_filename)
    folder = backup_dir(settings)
    folder.mkdir(parents=True, exist_ok=True)
    now = utc_now()
    safety = folder / f"safety-before-restore-{now:%Y%m%d-%H%M%S}.mdb"
    snapshot_database(
        settings.database_path,
        safety,
        source_key=key,
        dest_key=key,
    )
    temp = settings.data_dir / f"{settings.db_filename}.restore{secrets.token_hex(4)}"
    try:
        snapshot_database(
            source_path,
            temp,
            source_passphrase=passphrase,
            dest_key=key,
        )
        if not check_integrity(temp, key=key):
            raise InvalidInputError("Restored copy failed the integrity check.")
        os.replace(temp, settings.database_path)
    finally:
        for suffix in ("", "-wal", "-shm", "-journal"):
            leftover = Path(f"{temp}{suffix}")
            if leftover.exists():
                leftover.unlink()
        for suffix in ("-wal", "-shm", "-journal"):
            side = Path(f"{settings.database_path}{suffix}")
            if side.exists():
                with contextlib.suppress(OSError):
                    side.unlink()
    # Rebuild WAL state and record the restore in the restored database.
    engine = create_db_engine(settings)
    try:
        with Session(engine) as session:
            session.connection().exec_driver_sql("PRAGMA wal_checkpoint(TRUNCATE)")
            with immediate_transaction(session):
                append_audit_entry(
                    session,
                    action=ACTION_BACKUP_RESTORED,
                    actor=actor,
                    entity_type="backup",
                    entity_id=source_path.name,
                    summary=f"Restored database from {source_path.name}",
                    detail={
                        "source": source_path.name,
                        "schema_revision": revision,
                        "safety_copy": safety.name,
                    },
                )
    finally:
        engine.dispose()
    info = _info_from_sidecar(source_path)
    return RestoreResult(
        info=BackupInfo(
            file_name=info.file_name,
            created_at=info.created_at,
            size_bytes=info.size_bytes,
            app_version=info.app_version,
            schema_revision=revision,
            label=info.label,
            sha256=info.sha256,
            last_audit_hash=info.last_audit_hash,
            last_audit_seq=info.last_audit_seq,
            last_sale_invoice_no=info.last_sale_invoice_no,
            stock_value_paise=info.stock_value_paise,
            copied_to=[],
        ),
        safety_copy=safety.name,
    )


def delete_backup(settings: Settings, file_name: str, actor: Actor | None = None) -> None:
    """Delete one backup file and its sidecar, then write an audit entry."""
    path = resolve_backup_file(settings, file_name)
    path.unlink()
    sidecar = _sidecar_path(path)
    if sidecar.exists():
        sidecar.unlink()
    engine = create_db_engine(settings)
    try:
        with Session(engine) as session, immediate_transaction(session):
            append_audit_entry(
                session,
                action=ACTION_BACKUP_DELETED,
                actor=actor,
                entity_type="backup",
                entity_id=file_name,
                summary=f"Deleted backup {file_name}",
                detail={"file_name": file_name},
            )
    finally:
        engine.dispose()
