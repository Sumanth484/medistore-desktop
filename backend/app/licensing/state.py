"""Local subscription state machine and enforcement state."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy.orm import Session

from app.common.clock import utc_now
from app.config import Settings
from app.db.models import Setting

LICENCE_CERT_KEY = "licensing.licence_certificate"
DEVICE_CERT_KEY = "licensing.device_certificate"
LAST_VALIDATION_KEY = "licensing.last_successful_validation"
HIGH_WATER_KEY = "licensing.high_water_time"
TRIAL_STARTED_KEY = "licensing.trial_started"

READ_ONLY_STATES = {
    "expired",
    "trial_expired",
    "suspended",
    "revoked",
    "deactivated",
    "invalid_certificate",
    "device_mismatch",
}


@dataclass(frozen=True)
class LicensingStatus:
    state: str
    read_only: bool
    message: str
    licence_id: str | None = None
    expires_at: datetime | None = None
    trial_ends_at: datetime | None = None
    last_validation_at: datetime | None = None


def get_setting(session: Session, key: str) -> str | None:
    row = session.get(Setting, key)
    return row.value if row is not None else None


def set_setting(session: Session, key: str, value: str) -> None:
    row = session.get(Setting, key)
    if row is None:
        session.add(Setting(key=key, value=value))
    else:
        row.value = value
        row.updated_at = utc_now()


def parse_utc(value: str | None) -> datetime | None:
    if not value:
        return None
    text = value.strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=UTC)
    return parsed.astimezone(UTC)


def update_high_water(session: Session, candidate: datetime) -> datetime:
    candidate = candidate.astimezone(UTC)
    previous = parse_utc(get_setting(session, HIGH_WATER_KEY))
    high = candidate if previous is None or candidate > previous else previous
    set_setting(session, HIGH_WATER_KEY, high.isoformat().replace("+00:00", "Z"))
    return high


def start_trial(session: Session, now: datetime | None = None) -> datetime:
    current = (now or utc_now()).astimezone(UTC)
    existing = parse_utc(get_setting(session, TRIAL_STARTED_KEY))
    if existing is not None:
        return existing
    set_setting(session, TRIAL_STARTED_KEY, current.isoformat().replace("+00:00", "Z"))
    session.commit()
    return current


def trial_status(session: Session, trial_days: int, now: datetime | None = None) -> LicensingStatus:
    current = (now or utc_now()).astimezone(UTC)
    started = parse_utc(get_setting(session, TRIAL_STARTED_KEY))
    if started is None:
        started = start_trial(session, current)
    ends = started + timedelta(days=trial_days)
    if current >= ends:
        return LicensingStatus(
            state="trial_expired",
            read_only=True,
            message="The 30-day trial has ended. Activate a licence.",
            trial_ends_at=ends,
        )
    return LicensingStatus(
        state="trial",
        read_only=False,
        message="Trial is active.",
        trial_ends_at=ends,
    )


def local_status(
    session: Session,
    trial_days: int,
    *,
    settings: Settings,
    now: datetime | None = None,
) -> LicensingStatus:
    current = (now or utc_now()).astimezone(UTC)
    current = update_high_water(session, current)
    licence_token = get_setting(session, LICENCE_CERT_KEY)
    device_token = get_setting(session, DEVICE_CERT_KEY)
    last_validation = parse_utc(get_setting(session, LAST_VALIDATION_KEY))
    if not licence_token or not device_token:
        session.commit()
        return trial_status(session, trial_days, current)

    from app.licensing.certificates import CertificateError, verify_certificates

    try:
        from app.licensing.identity import fingerprint_hash, load_or_create_identity

        device_id, _ = load_or_create_identity(settings.data_dir)
        verified = verify_certificates(
            licence_token,
            device_token,
            settings=settings,
            device_id=device_id,
            fingerprint_hash=fingerprint_hash(),
        )
    except (CertificateError, RuntimeError) as exc:
        session.commit()
        message = str(exc)
        mismatch_words = ("different", "match", "mismatch")
        state = (
            "device_mismatch"
            if any(word in message.lower() for word in mismatch_words)
            else "invalid_certificate"
        )
        return LicensingStatus(state=state, read_only=True, message=message)

    licence = verified.licence
    device = verified.device
    expires = current if False else parse_utc(get_setting(session, HIGH_WATER_KEY)) or current
    if device.status in {"deactivated", "replaced", "rejected"}:
        session.commit()
        return LicensingStatus(
            "deactivated",
            True,
            "This device has been deactivated.",
            licence.licence_id,
            licence.expires_at,
        )
    if licence.status == "suspended":
        session.commit()
        return LicensingStatus(
            "suspended",
            True,
            "This licence is suspended.",
            licence.licence_id,
            licence.expires_at,
        )
    if licence.status == "revoked":
        session.commit()
        return LicensingStatus(
            "revoked",
            True,
            "This licence has been revoked.",
            licence.licence_id,
            licence.expires_at,
        )

    term_end = licence.expires_at.astimezone(UTC)
    grace_end = term_end + timedelta(days=licence.offline_grace_days)
    if last_validation is not None:
        validation_deadline = last_validation + timedelta(days=licence.offline_grace_days)
        grace_end = max(grace_end, validation_deadline)

    if term_end < expires:
        if grace_end <= expires:
            session.commit()
            return LicensingStatus(
                "expired",
                True,
                "The licence grace period has ended.",
                licence.licence_id,
                term_end,
                last_validation_at=last_validation,
            )
        session.commit()
        return LicensingStatus(
            "grace",
            False,
            "Licence is in offline grace.",
            licence.licence_id,
            term_end,
            last_validation_at=last_validation,
        )
    session.commit()
    return LicensingStatus(
        "active",
        False,
        "Licence is active.",
        licence.licence_id,
        term_end,
        last_validation_at=last_validation,
    )
