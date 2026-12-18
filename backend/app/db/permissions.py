"""Restrict Windows permissions on the data folder.

Only the current Windows user and the Administrators group can access the
data folder and the files inside it. New files inherit the same permissions.
"""

from __future__ import annotations

import functools
import os
import re
import subprocess
import sys
from pathlib import Path

ADMINISTRATORS_SID = "S-1-5-32-544"
_SID_PATTERN = re.compile(r"S-1-[0-9]+(?:-[0-9]+)+")
_CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def _system32(tool: str) -> Path:
    system_root = os.environ.get("SYSTEMROOT", r"C:\Windows")
    return Path(system_root) / "System32" / tool


@functools.lru_cache(maxsize=1)
def current_user_sid() -> str:
    """Return the SID string of the Windows account running this process."""
    result = subprocess.run(
        [str(_system32("whoami.exe")), "/user", "/fo", "csv", "/nh"],
        capture_output=True,
        text=True,
        check=True,
        creationflags=_CREATE_NO_WINDOW,
    )
    match = _SID_PATTERN.search(result.stdout)
    if match is None:
        raise RuntimeError("Cannot find the current Windows user SID.")
    return match.group(0)


def restrict_to_current_user(folder: Path) -> None:
    """Allow access to folder and everything inside it only to the current user and Administrators.

    Does nothing outside Windows. Existing permissions on items inside the
    folder are cleared first, then inherited permissions are replaced with
    grants for the current user and Administrators only.
    """
    if sys.platform != "win32":
        return
    folder.mkdir(parents=True, exist_ok=True)
    icacls = str(_system32("icacls.exe"))
    _run_icacls([icacls, str(folder), "/reset", "/T"])
    sid = current_user_sid()
    _run_icacls(
        [
            icacls,
            str(folder),
            "/inheritance:r",
            "/grant:r",
            f"*{sid}:(OI)(CI)F",
            f"*{ADMINISTRATORS_SID}:(OI)(CI)F",
        ]
    )


def _run_icacls(command: list[str]) -> None:
    result = subprocess.run(
        command,
        capture_output=True,
        text=True,
        creationflags=_CREATE_NO_WINDOW,
    )
    if result.returncode != 0:
        message = (result.stderr or result.stdout).strip()
        raise RuntimeError(f"Failed to set data folder permissions: {message}")
