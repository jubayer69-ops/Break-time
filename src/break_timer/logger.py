"""Append-only CSV activity log stored in the per-user data folder.

Nothing is written inside the repository: the default location is
``%APPDATA%/break-timer/events.csv`` on Windows,
``~/Library/Application Support/break-timer/events.csv`` on macOS and
``$XDG_DATA_HOME/break-timer/events.csv`` on Linux.
"""

from __future__ import annotations

import csv
import threading
from datetime import datetime
from pathlib import Path

from .config import log_dir

FIELDNAMES = ("timestamp", "event", "detail")


class CsvLogger:
    """Thread-safe CSV logger that silently degrades when the disk is read-only."""

    def __init__(self, path: Path | str | None = None) -> None:
        self._path = Path(path) if path is not None else log_dir() / "events.csv"
        self._lock = threading.Lock()
        self._ready = False

    @property
    def path(self) -> Path:
        """Where the CSV is written."""
        return self._path

    def log(self, event: str, detail: str = "") -> None:
        """Append one row. Logging failures must never break the timer."""
        row = (datetime.now().isoformat(timespec="seconds"), event, detail)
        with self._lock:
            try:
                self._path.parent.mkdir(parents=True, exist_ok=True)
                new_file = not self._path.exists() or self._path.stat().st_size == 0
                with self._path.open("a", newline="", encoding="utf-8") as handle:
                    writer = csv.writer(handle)
                    if new_file and not self._ready:
                        writer.writerow(FIELDNAMES)
                    writer.writerow(row)
                self._ready = True
            except OSError:
                return

    def tail(self, limit: int = 5) -> list[tuple[str, str, str]]:
        """Return the last ``limit`` rows (used by the daily summary in tests)."""
        if not self._path.exists():
            return []
        with self._lock:
            try:
                with self._path.open("r", newline="", encoding="utf-8") as handle:
                    rows = [tuple(row) for row in csv.reader(handle)][1:]
            except OSError:
                return []
        return [row for row in rows if len(row) == 3][-limit:]
