"""HTTP client for the central licensing server using urllib."""

from __future__ import annotations

import hashlib
import json
import platform
import urllib.error
import urllib.request
from dataclasses import dataclass
from datetime import UTC, datetime

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from app.common.signing import canonical_json
from app.licensing.identity import fingerprint_hash


class LicensingNetworkError(RuntimeError):
    pass


@dataclass(frozen=True)
class ActivationResult:
    licence_certificate: str
    device_certificate: str
    status: str


def _url(base_url: str, path: str, development: bool = False) -> str:
    base = base_url.strip().rstrip("/")
    local_http = base.startswith("http://localhost") or base.startswith("http://127.0.0.1")
    if not base.startswith("https://") and not (development and local_http):
        raise LicensingNetworkError("The licensing server URL must use HTTPS.")
    return base + path


def _post_json(
    base_url: str,
    path: str,
    payload: dict[str, object],
    *,
    development: bool = False,
) -> dict[str, object]:
    body = json.dumps(payload, ensure_ascii=True, separators=(",", ":")).encode("utf-8")
    request = urllib.request.Request(
        _url(base_url, path, development),
        data=body,
        headers={"Content-Type": "application/json", "Accept": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=8) as response:
            result = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        try:
            detail = json.loads(exc.read().decode("utf-8"))
        except (json.JSONDecodeError, UnicodeDecodeError):
            detail = {"detail": "Licensing server rejected the request."}
        message = detail.get("detail") or detail.get("code")
        raise LicensingNetworkError(str(message or "Licensing request failed.")) from exc
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise LicensingNetworkError("Unable to reach the licensing server.") from exc
    if not isinstance(result, dict):
        raise LicensingNetworkError("Licensing server returned an invalid response.")
    return result


def activate(
    base_url: str,
    activation_key: str,
    device_id: str,
    private_key: Ed25519PrivateKey,
    *,
    development: bool = False,
) -> ActivationResult:
    timestamp = datetime.now(UTC).isoformat().replace("+00:00", "Z")
    public_key = private_key.public_key().public_bytes_raw().hex()
    payload: dict[str, object] = {
        "activation_key": activation_key,
        "device_id": device_id,
        "fingerprint_hash": fingerprint_hash(),
        "public_key": public_key,
        "display_name": platform.node() or "Medistore PC",
        "os_version": platform.platform(),
        "app_version": "0.1.0",
        "request_timestamp": timestamp,
    }
    signed_payload = {key: value for key, value in payload.items()}
    message = b"activate\n" + canonical_json(signed_payload)
    signature = private_key.sign(message).hex()
    result = _post_json(
        base_url,
        "/api/v1/devices/activate",
        {**payload, "request_signature": signature},
        development=development,
    )
    licence_certificate = result.get("licence_certificate")
    device_certificate = result.get("device_certificate")
    if not isinstance(licence_certificate, str) or not isinstance(device_certificate, str):
        raise LicensingNetworkError("Licensing server returned incomplete certificates.")
    status_value = result.get("status")
    return ActivationResult(
        licence_certificate=licence_certificate,
        device_certificate=device_certificate,
        status=status_value if isinstance(status_value, str) else "unknown",
    )


def revalidate(
    base_url: str,
    device_id: str,
    private_key: Ed25519PrivateKey,
    *,
    development: bool = False,
) -> dict[str, object]:
    timestamp = datetime.now(UTC).isoformat().replace("+00:00", "Z")
    body = b""
    body_hash = hashlib.sha256(body).hexdigest()
    message = f"POST\n/api/v1/devices/revalidate\n{timestamp}\n{body_hash}".encode("ascii")
    signature = private_key.sign(message).hex()
    request = urllib.request.Request(
        _url(base_url, "/api/v1/devices/revalidate", development),
        data=body,
        headers={
            "X-Device-Id": device_id,
            "X-Timestamp": timestamp,
            "X-Signature": signature,
            "Accept": "application/json",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=8) as response:
            result = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        try:
            detail = json.loads(exc.read().decode("utf-8"))
        except (json.JSONDecodeError, UnicodeDecodeError):
            detail = {"detail": "Licensing server rejected revalidation."}
        message = detail.get("detail") or detail.get("code")
        raise LicensingNetworkError(str(message or "Revalidation failed.")) from exc
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise LicensingNetworkError("Unable to reach the licensing server.") from exc
    if not isinstance(result, dict):
        raise LicensingNetworkError("Licensing server returned an invalid response.")
    return result
