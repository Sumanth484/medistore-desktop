"""Minimal Medistore desktop shell.

Starts the FastAPI backend on a free 127.0.0.1 port and opens the UI in a
pywebview window. Stops the backend when the window closes.
"""

from __future__ import annotations

import base64
import binascii
import http.client
import os
import socket
import subprocess
import sys
import time
from pathlib import Path

import webview

IS_FROZEN = bool(getattr(sys, "frozen", False))
if IS_FROZEN:
    ROOT = Path(sys.executable).resolve().parent
else:
    ROOT = Path(__file__).resolve().parent.parent
BACKEND_DIR = ROOT / "backend"
DEFAULT_UI_URL = "http://127.0.0.1:5173"
WINDOW_TITLE = "Medistore"
WINDOW_SIZE = (1280, 800)
WINDOW_MIN_SIZE = (1024, 700)
STARTUP_TIMEOUT_S = 60.0


def desktop_log_path() -> Path | None:
    """Return the backend output log path, or None if the folder cannot be made."""
    override = os.environ.get("MEDISTORE_DATA_DIR")
    if override:
        data_dir = Path(override)
    elif sys.platform == "win32" and os.environ.get("PROGRAMDATA"):
        data_dir = Path(os.environ["PROGRAMDATA"]) / "Medistore"
    else:
        data_dir = Path.home() / ".local" / "share" / "medistore"
    try:
        log_dir = data_dir / "logs"
        log_dir.mkdir(parents=True, exist_ok=True)
        return log_dir / "backend-console.log"
    except OSError:
        return None


def read_log_tail(path: Path | None, lines: int = 20) -> str:
    """Return the last lines of the backend log, or an empty string."""
    if path is None or not path.is_file():
        return ""
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""
    return "\n".join(text.splitlines()[-lines:])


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
    """Start the bundled backend or the development Uvicorn process."""
    if IS_FROZEN:
        backend_exe = BACKEND_DIR / "MedistoreBackend" / "MedistoreBackend.exe"
        if not backend_exe.is_file():
            raise FileNotFoundError(f"Packaged backend not found: {backend_exe}")
        command = [str(backend_exe), "--host", "127.0.0.1", "--port", str(port)]
        working_directory = backend_exe.parent
    else:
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
        working_directory = BACKEND_DIR

    environment = os.environ.copy()
    frontend_dist = ROOT / "frontend" / "dist"
    if (frontend_dist / "index.html").is_file():
        environment["MEDISTORE_FRONTEND_DIST_DIR"] = str(frontend_dist)

    creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    log_path = desktop_log_path()
    if log_path is not None:
        environment["MEDISTORE_STARTUP_LOG"] = str(log_path.parent / "backend-startup.log")
        try:
            with open(log_path, "ab") as log_file:
                header = (
                    f"\n=== Desktop shell starts backend at {time.strftime('%Y-%m-%d %H:%M:%S')} "
                    f"(port {port}) ===\n"
                )
                log_file.write(header.encode("utf-8"))
                log_file.flush()
                return subprocess.Popen(
                    command,
                    cwd=working_directory,
                    env=environment,
                    creationflags=creationflags,
                    stdout=log_file,
                    stderr=subprocess.STDOUT,
                )
        except OSError:
            pass
    return subprocess.Popen(
        command,
        cwd=working_directory,
        env=environment,
        creationflags=creationflags,
    )


def _probe_backend(port: int) -> bool:
    """Check /health with a direct localhost connection. Ignore system proxies."""
    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=1)
    try:
        connection.request("GET", "/health")
        response = connection.getresponse()
        response.read()
        return response.status == 200
    except (OSError, http.client.HTTPException):
        return False
    finally:
        connection.close()


def _startup_details() -> str:
    """Return the tail of the backend logs, or the log folder path."""
    log_path = desktop_log_path()
    if log_path is None:
        return ""
    log_dir = log_path.parent
    parts: list[str] = []
    for path in (log_path, log_dir / "backend-startup.log", log_dir / "medistore.log"):
        tail = read_log_tail(path)
        if tail:
            parts.append(f"--- {path.name} ---\n{tail}")
    if parts:
        return "\n".join(parts)
    return f"Log folder: {log_dir}"


def wait_for_backend(process: subprocess.Popen[bytes], port: int) -> None:
    """Wait until the backend answers, or raise an error."""
    deadline = time.monotonic() + STARTUP_TIMEOUT_S
    while time.monotonic() < deadline:
        if process.poll() is not None:
            detail = _startup_details()
            message = f"Backend exited early with code {process.returncode}."
            if detail:
                message = f"{message}\n{detail}"
            raise RuntimeError(message)
        if _probe_backend(port):
            return
        time.sleep(0.2)
    detail = _startup_details()
    message = (
        f"Backend did not answer on http://127.0.0.1:{port}/health "
        f"within {STARTUP_TIMEOUT_S:.0f} seconds."
    )
    if detail:
        message = f"{message}\n{detail}"
    raise TimeoutError(message)


class NativeApi:
    """Native actions for the web UI, exposed as window.pywebview.api."""

    def save_file(self, filename: str, content_base64: str) -> str | None:
        """Ask for a save location and write the decoded file there."""
        if not webview.windows:
            raise RuntimeError("No application window is open.")
        window = webview.windows[0]
        safe_name = Path(filename).name or "download.bin"
        try:
            content = base64.b64decode(content_base64, validate=True)
        except (binascii.Error, ValueError) as exc:
            raise ValueError("File content is not valid base64.") from exc
        selected = window.create_file_dialog(
            webview.FileDialog.SAVE,
            save_filename=safe_name,
        )
        if not selected:
            return None
        target = selected if isinstance(selected, str) else selected[0]
        Path(target).write_bytes(content)
        return target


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
    frontend_build = ROOT / "frontend" / "dist" / "index.html"
    has_frontend_build = frontend_build.is_file()
    ui_url_override = os.environ.get("MEDISTORE_UI_URL")
    use_dev_server = not has_frontend_build or ui_url_override is not None
    port = 8000 if use_dev_server else free_port()
    backend = start_backend(port)
    try:
        wait_for_backend(backend, port)
        default_ui_url = f"http://127.0.0.1:{port}" if has_frontend_build else DEFAULT_UI_URL
        ui_url = ui_url_override or default_ui_url
        webview.create_window(
            WINDOW_TITLE,
            ui_url,
            width=WINDOW_SIZE[0],
            height=WINDOW_SIZE[1],
            min_size=WINDOW_MIN_SIZE,
            js_api=NativeApi(),
        )
        webview.start()
    finally:
        stop_backend(backend)
    return 0


if __name__ == "__main__":
    sys.exit(main())
