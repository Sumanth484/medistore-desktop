"""Public device endpoints: activation and revalidation."""

from __future__ import annotations

from fastapi import APIRouter, Header, Request, status

from app.api.deps import DbSession
from app.api.schemas import DeviceActivateRequest
from app.config import Settings
from app.domain.devices import ActivationInput, activate_device, revalidate_device

router = APIRouter(prefix="/api/v1/devices", tags=["devices"])


def _settings(request: Request) -> Settings:
    resolved: Settings = request.app.state.settings
    return resolved


@router.post("/activate", status_code=status.HTTP_200_OK)
def activate_endpoint(
    payload: DeviceActivateRequest, request: Request, session: DbSession
) -> dict[str, object]:
    result = activate_device(
        session,
        _settings(request),
        ActivationInput(
            activation_key=payload.activation_key,
            device_id=payload.device_id,
            fingerprint_hash=payload.fingerprint_hash,
            public_key=payload.public_key,
            display_name=payload.display_name,
            os_version=payload.os_version,
            app_version=payload.app_version,
            request_timestamp=payload.request_timestamp,
            request_signature=payload.request_signature,
        ),
    )
    return {
        "licence_id": result.licence_id,
        "device_id": result.device_id,
        "status": result.status,
        "licence_certificate": result.licence_certificate,
        "device_certificate": result.device_certificate,
    }


@router.post("/revalidate")
async def revalidate_endpoint(
    request: Request,
    session: DbSession,
    x_device_id: str = Header(alias="X-Device-Id"),
    x_timestamp: str = Header(alias="X-Timestamp"),
    x_signature: str = Header(alias="X-Signature"),
) -> dict[str, object]:
    body = await request.body()
    result = revalidate_device(
        session,
        _settings(request),
        device_id=x_device_id.strip(),
        timestamp=x_timestamp.strip(),
        signature=x_signature.strip(),
        body=body,
        method=request.method,
        path=request.url.path,
    )
    return {
        "licence_id": result.licence_id,
        "device_id": result.device_id,
        "status": result.status,
        "device_status": result.device_status,
        "licence_certificate": result.licence_certificate,
        "device_certificate": result.device_certificate,
    }
