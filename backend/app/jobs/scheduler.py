"""Small background scheduler for daily backup and integrity checks.

The app runs one scheduler thread while the backend is alive. The thread waits
for a startup delay, then runs integrity checks, session cleanup and one
backup per day while it runs. Errors are logged and never stop the backend.
"""

from __future__ import annotations

import logging
import threading
from datetime import date

from sqlalchemy import Engine

from app.common.clock import utc_now
from app.config import Settings
from app.jobs.service import run_scheduled_jobs

logger = logging.getLogger("medistore")


class JobScheduler:
    """Daemon thread that runs scheduled jobs at a fixed interval."""

    def __init__(self, settings: Settings, engine: Engine) -> None:
        self._settings = settings
        self._engine = engine
        self._stop = threading.Event()
        self._last_backup_date: date | None = None
        self._thread = threading.Thread(target=self._run, name="medistore-jobs", daemon=True)

    def start(self) -> None:
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread.is_alive():
            self._thread.join(timeout=5)

    def _run(self) -> None:
        if self._stop.wait(self._settings.jobs_startup_delay_seconds):
            return
        interval_seconds = max(1, self._settings.jobs_interval_minutes) * 60
        while not self._stop.is_set():
            self.tick()
            if self._stop.wait(interval_seconds):
                return

    def tick(self) -> None:
        """Run one pass of the scheduled jobs."""
        now = utc_now()
        need_backup = self._last_backup_date != now.date()
        try:
            summary = run_scheduled_jobs(
                self._settings, self._engine, run_backup=need_backup, now=now
            )
        except Exception as exc:
            logger.warning("Scheduled job pass failed: %s", exc)
            return
        if need_backup and summary.get("backup") is not None:
            self._last_backup_date = now.date()


def start_scheduler(settings: Settings, engine: Engine) -> JobScheduler | None:
    """Start the scheduler when jobs are enabled."""
    if not settings.jobs_enabled:
        return None
    scheduler = JobScheduler(settings, engine)
    scheduler.start()
    return scheduler
