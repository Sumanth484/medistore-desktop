"""Convert database rows into JSON-friendly API dictionaries."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from app.common.clock import to_utc, utc_now
from app.common.signing import utc_iso
from app.db.models import AdminAuditLog, Customer, Device, Licence, LicenceEvent
from app.domain.certificates import effective_licence_status


def customer_out(customer: Customer, licence_count: int | None = None) -> dict[str, Any]:
    data: dict[str, Any] = {
        "id": str(customer.id),
        "name": customer.name,
        "contact_name": customer.contact_name,
        "phone": customer.phone,
        "email": customer.email,
        "address": customer.address,
        "notes": customer.notes,
        "is_active": customer.is_active,
        "created_at": utc_iso(customer.created_at),
        "updated_at": utc_iso(customer.updated_at),
    }
    if licence_count is not None:
        data["licence_count"] = licence_count
    return data


def licence_out(
    licence: Licence,
    *,
    active_devices: int,
    pending_devices: int,
    key_hint: str | None,
    now: datetime | None = None,
) -> dict[str, Any]:
    current = now or utc_now()
    effective = effective_licence_status(licence, current)
    customer = licence.customer
    return {
        "id": str(licence.id),
        "customer_id": str(licence.customer_id),
        "customer_name": customer.name if customer is not None else "",
        "status": licence.status,
        "effective_status": effective,
        "issued_at": utc_iso(licence.issued_at),
        "expires_at": utc_iso(licence.expires_at),
        "max_devices": licence.max_devices,
        "offline_grace_days": licence.offline_grace_days,
        "notes": licence.notes,
        "active_devices": active_devices,
        "pending_devices": pending_devices,
        "key_hint": key_hint,
        "created_at": utc_iso(licence.created_at),
        "updated_at": utc_iso(licence.updated_at),
    }


def device_out(device: Device) -> dict[str, Any]:
    licence = device.licence
    customer = licence.customer if licence is not None else None
    return {
        "id": str(device.id),
        "licence_id": str(device.licence_id),
        "licence_customer_name": customer.name if customer is not None else "",
        "licence_expires_at": utc_iso(licence.expires_at) if licence is not None else None,
        "device_id": device.device_id,
        "fingerprint_hash": device.fingerprint_hash,
        "public_key": device.public_key,
        "display_name": device.display_name,
        "os_version": device.os_version,
        "app_version": device.app_version,
        "status": device.status,
        "first_seen_at": utc_iso(device.first_seen_at),
        "last_seen_at": utc_iso(device.last_seen_at),
        "last_validation_at": (
            utc_iso(device.last_validation_at) if device.last_validation_at else None
        ),
        "deactivated_at": utc_iso(device.deactivated_at) if device.deactivated_at else None,
        "replaced_by_device_id": (
            str(device.replaced_by_device_id) if device.replaced_by_device_id else None
        ),
        "created_at": utc_iso(device.created_at),
    }


def event_out(event: LicenceEvent) -> dict[str, Any]:
    return {
        "id": str(event.id),
        "licence_id": str(event.licence_id),
        "device_id": str(event.device_id) if event.device_id else None,
        "event_type": event.event_type,
        "detail": event.detail,
        "created_at": utc_iso(event.created_at),
    }


def audit_out(entry: AdminAuditLog) -> dict[str, Any]:
    return {
        "id": str(entry.id),
        "admin_username": entry.admin_username,
        "action": entry.action,
        "target_type": entry.target_type,
        "target_id": entry.target_id,
        "summary": entry.summary,
        "before": entry.before,
        "after": entry.after,
        "created_at": utc_iso(entry.created_at),
    }


def as_utc_iso(value: datetime) -> str:
    return utc_iso(to_utc(value))
