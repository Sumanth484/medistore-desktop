"""Minimal Medistore desktop shell.

Starts the FastAPI backend on a free 127.0.0.1 port and opens the UI in a
pywebview window. Stops the backend when the window closes.
"""

from __future__ import annotations

import os
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

import webview

ROOT = Path(__file__).resolve().parent.parent
BACKEND_DIR = ROOT / "backend"
DEFAULT_UI_URL = "http://127.0.0.1:5173"
WINDOW_TITLE = "Medistore"
WINDOW_SIZE = (1280, 800)
WINDOW_MIN_SIZE = (1024, 700)
STARTUP_TIMEOUT_S = 20.0


def free_port() -> int:
    """Return one free TCP port on 127.0.0.1."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def backend_python() -> Path:
    """Return the Python in the backend virtual environment."""
    candidates = [
        BACKEND_DIR / ".venv" / "Scripts" / "python.exe",
        BACKEND_DIR / ".venv" / "bin" / "python",
    ]
    for path in candidates:
        if path.exists():
            return path
    raise FileNotFoundError(
        "Backend environment not found. Run 'uv sync' in the backend folder first."
    )


def start_backend(port: int) -> subprocess.Popen[bytes]:
    """Start uvicorn for the FastAPI app on 127.0.0.1:<port>."""
    command = [
        str(backend_python()),
        "-m",
        "uvicorn",
        "app.main:app",
        "--host",
        "127.0.0.1",
        "--port",
        str(port),
        "--log-level",
        "warning",
    ]
    creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    return subprocess.Popen(command, cwd=BACKEND_DIR, creationflags=creationflags)


def wait_for_backend(process: subprocess.Popen[bytes], port: int) -> None:
    """Wait until the backend answers, or raise an error."""
    url = f"http://127.0.0.1:{port}/openapi.json"
    deadline = time.monotonic() + STARTUP_TIMEOUT_S
    while time.monotonic() < deadline:
        if process.poll() is not None:
            raise RuntimeError(f"Backend exited early with code {process.returncode}.")
        try:
            with urllib.request.urlopen(url, timeout=1) as response:
                if response.status == 200:
                    return
        except (urllib.error.URLError, TimeoutError):
            time.sleep(0.2)
    raise TimeoutError(f"Backend did not answer on {url} within {STARTUP_TIMEOUT_S:.0f} seconds.")


def stop_backend(process: subprocess.Popen[bytes]) -> None:
    """Stop the backend process if it is still running."""
    if process.poll() is not None:
        return
    process.terminate()
    try:
        process.wait(timeout=5)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait(timeout=5)


def main() -> int:
    port = free_port()
    backend = start_backend(port)
    try:
        wait_for_backend(backend, port)
        ui_url = os.environ.get("MEDISTORE_UI_URL", DEFAULT_UI_URL)
        webview.create_window(
            WINDOW_TITLE,
            ui_url,
            width=WINDOW_SIZE[0],
            height=WINDOW_SIZE[1],
            min_size=WINDOW_MIN_SIZE,
        )
        webview.start()
    finally:
        stop_backend(backend)
    return 0


if __name__ == "__main__":
    sys.exit(main())
