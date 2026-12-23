"""Offline licence activation and trial status.

A licence is a signed JSON file made by the vendor tool. The app checks the
signature with its built-in public key, the expiry date and an optional machine
code. An expired or missing licence never blocks shop data: the status is shown
to the owner and day-to-day work continues.
"""

from __future__ import annotations

import hashlib
import platform
import sys
import uuid
from dataclasses import dataclass
from datetime import date, datetime, timedelta

from pydantic import BaseModel, ConfigDict, Field, ValidationError
from sqlalchemy.orm import Session

from app.audit.service import ACTION_LICENCE_ACTIVATED, Actor, append_audit_entry
from app.common.clock import utc_now
from app.common.signing import SignatureError, decode_signed_json
from app.config import Settings
from app.db.models import Setting
from app.db.transaction import immediate_transaction
from app.domain.errors import InvalidInputError

LICENCE_PREFIX = "MDS1"
LICENCE_SETTING_KEY = "licence"
TRIAL_SETTING_KEY = "licence_trial_started"


class LicencePayload(BaseModel):
    """Fields inside a signed licence file."""

    model_config = ConfigDict(extra="ignore")

    version: int = 1
    licence_id: str = Field(min_length=1, max_length=80)
    licensee: str = Field(min_length=1, max_length=160)
    issued_at: date
    expires_at: date
    machine_code: str | None = Field(default=None, max_length=40)
    features: list[str] = Field(default_factory=list)


@dataclass(frozen=True)
class LicenceStatus:
    status: str
    activated: bool
    message: str
    licence_id: str | None
    licensee: str | None
    issued_at: date | None
    expires_at: date | None
    days_left: int | None
    features: list[str]
    machine_code: str
    trial_ends_at: date | None
    trial_days_left: int | None


def machine_code() -> str:
    """Return a stable code for this computer, derived from the Windows MachineGuid."""
    raw = ""
    if sys.platform == "win32":
        try:
            import winreg

            with winreg.OpenKey(
                winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Cryptography"
            ) as key:
                value, _kind = winreg.QueryValueEx(key, "MachineGuid")
                raw = str(value)
        except OSError:
            raw = ""
    if not raw:
        raw = f"{platform.node()}-{uuid.getnode()}"
    digest = hashlib.sha256(raw.encode("utf-8")).hexdigest().upper()[:16]
    return "-".join(digest[index : index + 4] for index in range(0, 16, 4))


def parse_licence(token: str, public_key_hex: str) -> LicencePayload:
    """Verify the signature and fields of a licence token."""
    try:
        payload = decode_signed_json(token, public_key_hex, LICENCE_PREFIX)
    except SignatureError as exc:
        raise InvalidInputError(
            "Licence file is not valid or its signature does not match."
        ) from exc
    try:
        parsed = LicencePayload.model_validate(payload)
    except ValidationError as exc:
        raise InvalidInputError("Licence file is missing required fields.") from exc
    if parsed.version != 1:
        raise InvalidInputError("Licence file version is not supported.")
    if parsed.expires_at < parsed.issued_at:
        raise InvalidInputError("Licence expiry date is before its issue date.")
    return parsed


def _stored_licence(session: Session) -> str | None:
    row = session.get(Setting, LICENCE_SETTING_KEY)
    return row.value if row is not None else None


def _trial_start(session: Session, today: date) -> date:
    row = session.get(Setting, TRIAL_SETTING_KEY)
    if row is not None:
        try:
            return date.fromisoformat(row.value)
        except ValueError:
            pass
    with immediate_transaction(session):
        existing = session.get(Setting, TRIAL_SETTING_KEY)
        if existing is None:
            session.add(Setting(key=TRIAL_SETTING_KEY, value=today.isoformat()))
            session.flush()
            return today
        try:
            return date.fromisoformat(existing.value)
        except ValueError:
            existing.value = today.isoformat()
            return today


def licence_status(
    session: Session,
    settings: Settings,
    *,
    now: datetime | None = None,
) -> LicenceStatus:
    """Return the current licence or trial state. This never blocks access."""
    current = now or utc_now()
    today = current.date()
    code = machine_code()
    stored = _stored_licence(session)
    if stored is not None:
        try:
            payload = parse_licence(stored, settings.licence_public_key_hex)
        except InvalidInputError:
            return LicenceStatus(
                status="invalid",
                activated=False,
                message="The saved licence file is not valid. Activate a new licence.",
                licence_id=None,
                licensee=None,
                issued_at=None,
                expires_at=None,
                days_left=None,
                features=[],
                machine_code=code,
                trial_ends_at=None,
                trial_days_left=None,
            )
        days_left = (payload.expires_at - today).days
        expired = days_left < 0
        wrong_machine = payload.machine_code is not None and payload.machine_code != code
        if wrong_machine:
            status = "invalid_machine"
            message = "Licence belongs to a different computer."
        elif expired:
            status = "expired"
            message = "Licence has expired. Shop data stays available."
        else:
            status = "active"
            message = "Licence is active."
        return LicenceStatus(
            status=status,
            activated=not expired and not wrong_machine,
            message=message,
            licence_id=payload.licence_id,
            licensee=payload.licensee,
            issued_at=payload.issued_at,
            expires_at=payload.expires_at,
            days_left=days_left,
            features=payload.features,
            machine_code=code,
            trial_ends_at=None,
            trial_days_left=None,
        )
    started = _trial_start(session, today)
    trial_ends = started + timedelta(days=settings.trial_days)
    trial_left = (trial_ends - today).days
    if trial_left < 0:
        return LicenceStatus(
            status="trial_expired",
            activated=False,
            message="Trial period is over. Shop data stays available. Activate a licence.",
            licence_id=None,
            licensee=None,
            issued_at=None,
            expires_at=None,
            days_left=None,
            features=[],
            machine_code=code,
            trial_ends_at=trial_ends,
            trial_days_left=trial_left,
        )
    return LicenceStatus(
        status="trial",
        activated=True,
        message=f"Trial is active for {trial_left} more days.",
        licence_id=None,
        licensee=None,
        issued_at=None,
        expires_at=None,
        days_left=None,
        features=[],
        machine_code=code,
        trial_ends_at=trial_ends,
        trial_days_left=trial_left,
    )


def activate_licence(
    session: Session,
    settings: Settings,
    licence_key: str,
    *,
    actor: Actor | None = None,
    now: datetime | None = None,
) -> LicenceStatus:
    """Verify and save a licence file for this computer."""
    current = now or utc_now()
    payload = parse_licence(licence_key, settings.licence_public_key_hex)
    code = machine_code()
    if payload.machine_code is not None and payload.machine_code != code:
        raise InvalidInputError("Licence belongs to a different computer.")
    if payload.expires_at < current.date():
        raise InvalidInputError("Licence has expired.")
    with immediate_transaction(session):
        row = session.get(Setting, LICENCE_SETTING_KEY)
        if row is None:
            session.add(
                Setting(
                    key=LICENCE_SETTING_KEY,
                    value=licence_key.strip(),
                    updated_at=current,
                    updated_by=actor.user_id if actor is not None else None,
                )
            )
        else:
            row.value = licence_key.strip()
            row.updated_at = current
            row.updated_by = actor.user_id if actor is not None else None
        append_audit_entry(
            session,
            action=ACTION_LICENCE_ACTIVATED,
            actor=actor,
            entity_type="licence",
            entity_id=payload.licence_id,
            summary=f"Activated licence {payload.licence_id}",
            detail={
                "licence_id": payload.licence_id,
                "licensee": payload.licensee,
                "expires_at": payload.expires_at.isoformat(),
            },
            now=current,
        )
    return licence_status(session, settings, now=current)
