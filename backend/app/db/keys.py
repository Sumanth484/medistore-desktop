"""Database key file protected with Windows DPAPI.

The 32-byte random key is never written in plain form. It is wrapped with
Windows DPAPI (current-user scope) and stored base64 encoded in the key file.
Only the same Windows user account on this PC can unwrap it.
"""

from __future__ import annotations

import base64
import ctypes
import os
import secrets
import sys
from ctypes import wintypes
from pathlib import Path
from typing import Any

from app.db.permissions import restrict_to_current_user

KEY_BYTES = 32
FILE_HEADER = "MEDISTORE-DPAPI-1"


class _DataBlob(ctypes.Structure):
    _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]


def _dpapi() -> tuple[Any, Any, Any]:
    """Return the crypt32 and kernel32 functions, bound with correct types."""
    if sys.platform != "win32":
        raise RuntimeError("The database key uses Windows DPAPI and needs Windows.")
    crypt32 = ctypes.WinDLL("crypt32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    protect_data = crypt32.CryptProtectData
    protect_data.argtypes = [
        ctypes.POINTER(_DataBlob),
        wintypes.LPCWSTR,
        ctypes.POINTER(_DataBlob),
        ctypes.c_void_p,
        ctypes.c_void_p,
        wintypes.DWORD,
        ctypes.POINTER(_DataBlob),
    ]
    protect_data.restype = wintypes.BOOL
    unprotect_data = crypt32.CryptUnprotectData
    unprotect_data.argtypes = [
        ctypes.POINTER(_DataBlob),
        ctypes.POINTER(wintypes.LPWSTR),
        ctypes.POINTER(_DataBlob),
        ctypes.c_void_p,
        ctypes.c_void_p,
        wintypes.DWORD,
        ctypes.POINTER(_DataBlob),
    ]
    unprotect_data.restype = wintypes.BOOL
    local_free = kernel32.LocalFree
    local_free.argtypes = [ctypes.c_void_p]
    local_free.restype = ctypes.c_void_p
    return protect_data, unprotect_data, local_free


def _to_blob(data: bytes) -> tuple[_DataBlob, ctypes.Array[ctypes.c_char]]:
    buffer = ctypes.create_string_buffer(data, len(data))
    blob = _DataBlob(len(data), ctypes.cast(buffer, ctypes.POINTER(ctypes.c_char)))
    return blob, buffer


def _call_dpapi(data: bytes, *, protect: bool) -> bytes:
    protect_data, unprotect_data, local_free = _dpapi()
    blob_in, _buffer = _to_blob(data)
    blob_out = _DataBlob()
    if protect:
        ok = protect_data(
            ctypes.byref(blob_in),
            "Medistore database key",
            None,
            None,
            None,
            0,
            ctypes.byref(blob_out),
        )
        action = "protect"
    else:
        ok = unprotect_data(
            ctypes.byref(blob_in), None, None, None, None, 0, ctypes.byref(blob_out)
        )
        action = "unprotect"
    if not ok:
        raise OSError(ctypes.get_last_error(), f"Windows DPAPI failed to {action} the data.")
    handle = ctypes.cast(blob_out.pbData, ctypes.c_void_p)
    try:
        return ctypes.string_at(handle, blob_out.cbData)
    finally:
        local_free(handle)


def protect_key(key: bytes) -> bytes:
    """Wrap key bytes with Windows DPAPI for the current user."""
    return _call_dpapi(key, protect=True)


def unprotect_key(blob: bytes) -> bytes:
    """Unwrap DPAPI data for the current user."""
    return _call_dpapi(blob, protect=False)


def load_or_create_key(data_dir: Path, key_filename: str = "db.key") -> bytes:
    """Return the database key, creating a new DPAPI-wrapped key file if none exists.

    The data folder permissions are restricted to the current user and
    Administrators before the key file is created or read.
    """
    data_dir.mkdir(parents=True, exist_ok=True)
    restrict_to_current_user(data_dir)
    path = data_dir / key_filename
    if path.exists():
        return _read_key(path)
    key = secrets.token_bytes(KEY_BYTES)
    content = f"{FILE_HEADER}\n{base64.b64encode(protect_key(key)).decode('ascii')}\n"
    try:
        descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError:
        return _read_key(path)
    with os.fdopen(descriptor, "w", encoding="ascii") as handle:
        handle.write(content)
    return key


def _read_key(path: Path) -> bytes:
    lines = path.read_text(encoding="ascii").splitlines()
    if len(lines) != 2 or lines[0].strip() != FILE_HEADER:
        raise ValueError(f"Database key file is not a DPAPI key file: {path}")
    try:
        blob = base64.b64decode(lines[1].strip(), validate=True)
        key = unprotect_key(blob)
    except (ValueError, OSError) as exc:
        raise ValueError(f"Database key file cannot be decrypted on this account: {path}") from exc
    if len(key) != KEY_BYTES:
        raise ValueError(f"Database key must be {KEY_BYTES} bytes: {path}")
    return key
