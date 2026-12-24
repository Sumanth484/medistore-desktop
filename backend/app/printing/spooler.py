"""Windows print spooler adapter for raw ESC/POS receipt jobs.

This module is the only place that talks to ``win32print``. Tests replace
``_load_win32print`` with a fake module so they run on any operating system.
"""

from __future__ import annotations

import sys
from contextlib import suppress
from dataclasses import dataclass
from typing import Any

from app.domain.errors import (
    PrinterQueueUnavailableError,
    PrintSubmissionError,
)


@dataclass(frozen=True)
class PrinterQueue:
    name: str
    port_name: str
    status_flags: int
    status_text: str
    is_default: bool


@dataclass(frozen=True)
class PrinterStatus:
    printer_name: str
    available: bool
    online: bool
    status_flags: int
    status_text: str
    pending_jobs: int


STATUS_FLAGS: tuple[tuple[int, str], ...] = (
    (0x00000001, "Paused"),
    (0x00000002, "Error"),
    (0x00000004, "Pending deletion"),
    (0x00000008, "Paper jam"),
    (0x00000010, "Paper out"),
    (0x00000020, "Manual feed"),
    (0x00000040, "Paper problem"),
    (0x00000080, "Offline"),
    (0x00000100, "Active"),
    (0x00000200, "Busy"),
    (0x00000400, "Printing"),
    (0x00000800, "Output bin full"),
    (0x00001000, "Not available"),
    (0x00002000, "Waiting"),
    (0x00004000, "Processing"),
    (0x00008000, "Initializing"),
    (0x00010000, "Warming up"),
    (0x00020000, "Toner low"),
    (0x00040000, "No toner"),
    (0x00080000, "Page punt"),
    (0x00100000, "User intervention"),
    (0x00200000, "Out of memory"),
    (0x00400000, "Cover open"),
    (0x00800000, "Server unknown"),
    (0x01000000, "Power save"),
)

BLOCKING_STATUS_FLAGS: tuple[tuple[int, str], ...] = (
    (0x00000001, "Paused"),
    (0x00000002, "Error"),
    (0x00000008, "Paper jam"),
    (0x00000010, "Paper out"),
    (0x00000040, "Paper problem"),
    (0x00000080, "Offline"),
    (0x00001000, "Not available"),
    (0x00100000, "User intervention"),
    (0x00400000, "Cover open"),
)


def status_text(flags: int) -> str:
    """Return a human-readable summary of Windows printer status bits."""
    names = [name for bit, name in STATUS_FLAGS if flags & bit]
    if names:
        return ", ".join(names)
    if flags:
        return f"Status code 0x{flags:08X}"
    return "Ready"


def blocking_problems(flags: int) -> list[str]:
    """Return status names that stop paper from printing."""
    return [name for bit, name in BLOCKING_STATUS_FLAGS if flags & bit]


def describe_error(exc: BaseException) -> str:
    """Return a short spooler error message without sensitive data."""
    winerror = getattr(exc, "winerror", None)
    strerror = getattr(exc, "strerror", None)
    if isinstance(winerror, int) and strerror:
        return f"{strerror} (Windows error {winerror})"
    raw_args: tuple[object, ...] = tuple(exc.args)
    if len(raw_args) == 3 and isinstance(raw_args[0], int):
        return f"{raw_args[2]} (Windows error {raw_args[0]})"
    return str(exc) or exc.__class__.__name__


def _load_win32print() -> Any:
    if sys.platform != "win32":
        raise PrinterQueueUnavailableError("Automatic printing is supported on Windows only.")
    try:
        import win32print
    except ImportError as exc:
        raise PrinterQueueUnavailableError(
            "Windows printing support is not installed (pywin32)."
        ) from exc
    return win32print


def _row_get(row: Any, *keys: str) -> Any:
    if isinstance(row, dict):
        for key in keys:
            if key in row and row[key] is not None:
                return row[key]
    return None


def _open_printer(wp: Any, printer_name: str) -> Any:
    try:
        return wp.OpenPrinter(printer_name)
    except Exception as exc:
        raise PrinterQueueUnavailableError(
            f"Printer '{printer_name}' is not available. "
            f"Check that the Windows driver is installed and the USB cable is connected. "
            f"({describe_error(exc)})"
        ) from exc


def list_printer_queues() -> list[PrinterQueue]:
    """List installed local and connected Windows printer queues."""
    wp = _load_win32print()
    try:
        default_name = ""
        with suppress(Exception):
            default_name = str(wp.GetDefaultPrinter() or "")
        rows = wp.EnumPrinters(
            wp.PRINTER_ENUM_LOCAL | wp.PRINTER_ENUM_CONNECTIONS,
            None,
            2,
        )
    except Exception as exc:
        raise PrinterQueueUnavailableError(
            f"Could not list Windows printers: {describe_error(exc)}"
        ) from exc

    queues: list[PrinterQueue] = []
    for row in rows or []:
        name = str(_row_get(row, "printerName", "pPrinterName") or "").strip()
        if not name:
            continue
        flags = int(_row_get(row, "status", "Status") or 0)
        port_name = str(_row_get(row, "portName", "pPortName") or "")
        queues.append(
            PrinterQueue(
                name=name,
                port_name=port_name,
                status_flags=flags,
                status_text=status_text(flags),
                is_default=bool(default_name) and name.lower() == default_name.lower(),
            )
        )
    queues.sort(key=lambda queue: queue.name.lower())
    return queues


def get_printer_status(printer_name: str) -> PrinterStatus:
    """Read the current status of one Windows printer queue."""
    wp = _load_win32print()
    handle = _open_printer(wp, printer_name)
    try:
        try:
            info = wp.GetPrinter(handle, 2)
            pending = wp.EnumJobs(handle, 0, 99, 1) or []
        except Exception as exc:
            raise PrinterQueueUnavailableError(
                f"Could not read the status of printer '{printer_name}': {describe_error(exc)}"
            ) from exc
    finally:
        with suppress(Exception):
            wp.ClosePrinter(handle)

    flags = int(_row_get(info, "Status", "status") or 0)
    problems = blocking_problems(flags)
    return PrinterStatus(
        printer_name=printer_name,
        available=True,
        online=not problems,
        status_flags=flags,
        status_text=status_text(flags),
        pending_jobs=len(list(pending)),
    )


def submit_raw_job(printer_name: str, data: bytes, document_name: str) -> int:
    """Submit RAW bytes to a Windows printer queue and return the spooler job ID."""
    wp = _load_win32print()
    handle = _open_printer(wp, printer_name)
    job_id: int | None = None
    try:
        try:
            job_id = int(wp.StartDocPrinter(handle, 1, (document_name, None, "RAW")))
        except Exception as exc:
            raise PrintSubmissionError(
                f"Windows spooler did not accept the print job: {describe_error(exc)}"
            ) from exc

        failed = False
        try:
            try:
                wp.StartPagePrinter(handle)
                written = int(wp.WritePrinter(handle, data))
                if written != len(data):
                    raise PrintSubmissionError(
                        f"The printer accepted only {written} of {len(data)} bytes."
                    )
                wp.EndPagePrinter(handle)
            except PrintSubmissionError:
                failed = True
                raise
            except Exception as exc:
                failed = True
                raise PrintSubmissionError(
                    f"Windows spooler did not accept the print job: {describe_error(exc)}"
                ) from exc
        finally:
            if failed and job_id is not None:
                with suppress(Exception):
                    wp.SetJob(
                        handle,
                        job_id,
                        0,
                        None,
                        getattr(wp, "JOB_CONTROL_CANCEL", 2),
                    )
            with suppress(Exception):
                wp.EndDocPrinter(handle)
    finally:
        with suppress(Exception):
            wp.ClosePrinter(handle)
    if job_id is None:
        raise PrintSubmissionError("Windows spooler did not return a print job ID.")
    return job_id
