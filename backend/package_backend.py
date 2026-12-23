"""Bundled backend executable entry point.

Writes a small startup trace to ``<data_dir>/logs/backend-startup.log`` before
heavy imports, so a crash during startup can be located on a problem machine.
"""

from __future__ import annotations

import argparse
import contextlib
import faulthandler
import os
import sys
import time
from pathlib import Path
from typing import Any, TextIO


class StartupTrace:
    """Append startup progress markers to stderr and one log file."""

    def __init__(self) -> None:
        self._handle: TextIO | None = None
        self._busy = False
        path = self._log_path()
        if path is not None:
            try:
                self._handle = open(path, "a", encoding="utf-8", buffering=1)  # noqa: SIM115
            except OSError:
                self._handle = None

    @staticmethod
    def _log_path() -> Path | None:
        override = os.environ.get("MEDISTORE_STARTUP_LOG")
        if override:
            path = Path(override)
        else:
            raw = os.environ.get("MEDISTORE_DATA_DIR")
            if raw:
                data_dir = Path(raw)
            elif sys.platform == "win32" and os.environ.get("PROGRAMDATA"):
                data_dir = Path(os.environ["PROGRAMDATA"]) / "Medistore"
            else:
                data_dir = Path.home() / ".local" / "share" / "medistore"
            path = data_dir / "logs" / "backend-startup.log"
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
        except OSError:
            return None
        return path

    def close(self) -> None:
        if self._handle is not None:
            try:
                self._handle.close()
            finally:
                self._handle = None

    def mark(self, message: str) -> None:
        line = f"{time.strftime('%Y-%m-%d %H:%M:%S')} {message}"
        with contextlib.suppress(OSError):
            print(line, file=sys.stderr, flush=True)
        if self._handle is not None:
            with contextlib.suppress(OSError):
                self._handle.write(line + "\n")
                self._handle.flush()

    def audit(self, event: str, args: tuple[Any, ...]) -> None:
        """Log each module import so the last line shows where startup stopped."""
        if event != "import" or self._busy:
            return
        self._busy = True
        try:
            name = str(args[0]) if args else "?"
            self.mark(f"import {name}")
        finally:
            self._busy = False


def main() -> None:
    trace = StartupTrace()
    try:
        trace.mark("backend process started")
        trace.mark(f"python {sys.version.split()[0]} executable {sys.executable}")
        parser = argparse.ArgumentParser(description="Medistore local backend")
        parser.add_argument("--host", default="127.0.0.1")
        parser.add_argument("--port", type=int, required=True)
        args = parser.parse_args()
        trace.mark(f"arguments host={args.host} port={args.port}")
        if trace._handle is not None:
            faulthandler.enable(file=trace._handle, all_threads=True)
        sys.addaudithook(trace.audit)
        import uvicorn

        trace.mark("uvicorn imported")
        from app.main import app

        trace.mark("app imported")
        uvicorn.run(app, host=args.host, port=args.port, log_level="warning")
        trace.mark("uvicorn exited")
    finally:
        trace.close()


if __name__ == "__main__":
    main()
