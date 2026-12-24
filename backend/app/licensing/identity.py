"""Windows device identity and DPAPI-wrapped Ed25519 private key."""

from __future__ import annotations

import base64
import hashlib
import os
import platform
import sys
import uuid
import winreg
from pathlib import Path

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from app.db.keys import protect_key, unprotect_key
from app.db.permissions import restrict_to_current_user

DEVICE_ID_FILENAME = "device.id"
DEVICE_KEY_FILENAME = "device.key"
DEVICE_KEY_HEADER = "MEDISTORE-DEVICE-KEY-1"


class DamagedIdentityError(RuntimeError):
    pass


def fingerprint_hash() -> str:
    identifiers: list[str] = []
    if sys.platform == "win32":
        try:
            with winreg.OpenKey(
                winreg.HKEY_LOCAL_MACHINE,
                r"SOFTWARE\Microsoft\Cryptography",
            ) as key:
                value, _ = winreg.QueryValueEx(key, "MachineGuid")
                identifiers.append(f"machine_guid:{str(value).strip().lower()}")
        except OSError:
            pass
        try:
            import subprocess

            output = subprocess.check_output(
                ["wmic", "csproduct", "get", "UUID"],
                text=True,
                stderr=subprocess.DEVNULL,
                timeout=3,
            )
            rows = [row.strip() for row in output.splitlines() if row.strip()]
            if len(rows) > 1:
                identifiers.append(f"system_uuid:{rows[1].lower()}")
        except (OSError, subprocess.SubprocessError, subprocess.TimeoutExpired):
            pass
        try:
            import ctypes

            volume = ctypes.create_unicode_buffer(104)
            serial = ctypes.c_ulong()
            if ctypes.windll.kernel32.GetVolumeInformationW(
                "C:\\",
                volume,
                104,
                ctypes.byref(serial),
                None,
                None,
                None,
                0,
            ):
                identifiers.append(f"volume_serial:{serial.value:08x}")
        except (AttributeError, OSError):
            pass
    if not identifiers:
        identifiers.append(f"fallback_uuid:{uuid.getnode():012x}-{platform.node().lower()}")
    ordered = "\n".join(identifiers)
    return hashlib.sha256(ordered.encode("utf-8")).hexdigest()


def _read_device_id(path: Path) -> str:
    try:
        value = str(uuid.UUID(path.read_text(encoding="ascii").strip()))
    except (OSError, ValueError) as exc:
        raise DamagedIdentityError("Stored device identity is damaged.") from exc
    return value


def load_device_id(data_dir: Path) -> str:
    data_dir.mkdir(parents=True, exist_ok=True)
    restrict_to_current_user(data_dir)
    path = data_dir / DEVICE_ID_FILENAME
    if not path.exists():
        raise DamagedIdentityError("Device identity has not been created.")
    return _read_device_id(path)


def load_private_key(data_dir: Path) -> Ed25519PrivateKey:
    path = data_dir / DEVICE_KEY_FILENAME
    if not path.exists():
        raise DamagedIdentityError("Device private key is missing.")
    try:
        lines = path.read_text(encoding="ascii").splitlines()
        if len(lines) != 2 or lines[0] != DEVICE_KEY_HEADER:
            raise DamagedIdentityError("Device private key file is damaged.")
        blob = base64.b64decode(lines[1], validate=True)
        raw = unprotect_key(blob)
        if len(raw) != 32:
            raise DamagedIdentityError("Device private key is damaged.")
        return Ed25519PrivateKey.from_private_bytes(raw)
    except (OSError, ValueError) as exc:
        raise DamagedIdentityError("Device private key cannot be decrypted.") from exc


def create_identity(data_dir: Path) -> tuple[str, Ed25519PrivateKey]:
    data_dir.mkdir(parents=True, exist_ok=True)
    restrict_to_current_user(data_dir)
    device_id_path = data_dir / DEVICE_ID_FILENAME
    key_path = data_dir / DEVICE_KEY_FILENAME
    if device_id_path.exists() or key_path.exists():
        raise DamagedIdentityError(
            "Refusing to replace existing damaged or copied device identity."
        )

    device_id = str(uuid.uuid4())
    private_key = Ed25519PrivateKey.generate()
    device_id_descriptor = os.open(device_id_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(device_id_descriptor, "w", encoding="ascii") as handle:
        handle.write(device_id + "\n")

    raw = private_key.private_bytes_raw()
    content = f"{DEVICE_KEY_HEADER}\n{base64.b64encode(protect_key(raw)).decode('ascii')}\n"
    key_descriptor = os.open(key_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(key_descriptor, "w", encoding="ascii") as handle:
        handle.write(content)
    return device_id, private_key


def load_or_create_identity(data_dir: Path) -> tuple[str, Ed25519PrivateKey]:
    id_path = data_dir / DEVICE_ID_FILENAME
    key_path = data_dir / DEVICE_KEY_FILENAME
    if not id_path.exists() and not key_path.exists():
        raise DamagedIdentityError(
            "Device identity not created. Activate or replace this device first."
        )
    if not id_path.exists() or not key_path.exists():
        raise DamagedIdentityError(
            "Device identity is incomplete. Activation or replacement is required."
        )
    return load_device_id(data_dir), load_private_key(data_dir)
