"""Single-process scheduled execution-deadline monitor.

The worker only marks overdue in-flight commands UNKNOWN. It never retries,
redispatches or claims that a physical device stopped executing.
"""
from __future__ import annotations

import logging
import threading
from datetime import datetime, timezone
from typing import Any, Callable

LOGGER = logging.getLogger("farmweave.maintenance")


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


class ScheduledMaintenanceWorker:
    """Runs a bounded maintenance sweep on one local application process."""

    def __init__(self, sweep: Callable[[], dict[str, Any]], interval_seconds: float = 15.0):
        if isinstance(interval_seconds, bool) or not isinstance(interval_seconds, (int, float)):
            raise ValueError("Maintenance interval must be numeric.")
        if not 1.0 <= float(interval_seconds) <= 300.0:
            raise ValueError("Maintenance interval must be between 1 and 300 seconds.")
        self._sweep = sweep
        self.interval_seconds = float(interval_seconds)
        self._stop_event = threading.Event()
        self._lock = threading.Lock()
        self._thread: threading.Thread | None = None
        self._started_at: str | None = None
        self._last_started_at: str | None = None
        self._last_completed_at: str | None = None
        self._last_expired_count = 0
        self._total_expired_count = 0
        self._check_count = 0
        self._last_error: str | None = None
        self._last_run_id: str | None = None
        self._last_duration_ms: int | None = None
        self._state = "STOPPED"

    def start(self) -> None:
        with self._lock:
            if self._thread and self._thread.is_alive():
                return
            self._stop_event.clear()
            self._started_at = _utc_now()
            self._state = "STARTING"
            self._thread = threading.Thread(
                target=self._run,
                name="farmweave-deadline-monitor",
                daemon=True,
            )
            self._thread.start()

    def _run_once(self) -> None:
        started_at = _utc_now()
        with self._lock:
            self._last_started_at = started_at
        try:
            result = self._sweep()
            if not isinstance(result, dict):
                raise ValueError("Maintenance sweep must return an object.")
            expired_count = result.get("expired_count", 0)
            if isinstance(expired_count, bool) or not isinstance(expired_count, int) or expired_count < 0:
                raise ValueError("Maintenance sweep returned an invalid expired count.")
            run = result.get("maintenance_run") or {}
            if not isinstance(run, dict):
                raise ValueError("Maintenance sweep returned invalid run metadata.")
            duration_ms = run.get("duration_ms")
            if duration_ms is not None and (isinstance(duration_ms, bool) or not isinstance(duration_ms, int) or duration_ms < 0):
                raise ValueError("Maintenance sweep returned an invalid duration.")
            with self._lock:
                self._check_count += 1
                self._last_expired_count = expired_count
                self._total_expired_count += expired_count
                self._last_completed_at = _utc_now()
                self._last_error = None
                self._last_run_id = run.get("id")
                self._last_duration_ms = duration_ms
                self._state = "RUNNING"
        except Exception as exc:  # keep the worker alive; status remains visible
            LOGGER.exception("Scheduled execution-deadline sweep failed")
            with self._lock:
                self._check_count += 1
                self._last_expired_count = 0
                self._last_completed_at = _utc_now()
                self._last_error = f"{type(exc).__name__}: maintenance cycle failed; see local server log."
                self._state = "DEGRADED"

    def _run(self) -> None:
        while not self._stop_event.is_set():
            self._run_once()
            if self._stop_event.wait(self.interval_seconds):
                break
        with self._lock:
            self._state = "STOPPED"

    def stop(self, timeout: float = 3.0) -> None:
        self._stop_event.set()
        thread = self._thread
        if thread and thread.is_alive():
            thread.join(timeout=max(0.0, timeout))
        with self._lock:
            self._state = "STOPPED" if not (thread and thread.is_alive()) else "STOPPING"

    def status(self) -> dict[str, Any]:
        with self._lock:
            return {
                "state": self._state,
                "enabled": self._state in {"STARTING", "RUNNING", "DEGRADED", "STOPPING"},
                "interval_seconds": self.interval_seconds,
                "started_at": self._started_at,
                "last_started_at": self._last_started_at,
                "last_completed_at": self._last_completed_at,
                "check_count": self._check_count,
                "last_expired_count": self._last_expired_count,
                "total_expired_count": self._total_expired_count,
                "last_error": self._last_error,
                "last_run_id": self._last_run_id,
                "last_duration_ms": self._last_duration_ms,
                "policy": "MARK_UNKNOWN_NO_AUTOMATIC_RETRY",
            }
