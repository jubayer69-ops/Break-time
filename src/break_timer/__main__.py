"""Command line entry point: ``python -m break_timer`` or ``break-timer``.

Wiring only - the scheduling rules live in :mod:`break_timer.scheduler`, the
overlay in :mod:`break_timer.overlay` and the controls in
:mod:`break_timer.tray`.  Absolute imports are used here so the same file works
as a PyInstaller entry script.
"""

from __future__ import annotations

import argparse
import contextlib
import sys
import tkinter as tk
from datetime import datetime, timedelta
from tkinter import messagebox
from typing import Any

from break_timer import __version__
from break_timer.config import (
    Config,
    ConfigError,
    format_time,
    load_config,
    parse_time,
)
from break_timer.logger import CsvLogger
from break_timer.overlay import BreakOverlay
from break_timer.scheduler import Scheduler
from break_timer.sound import SoundPlayer
from break_timer.tray import ControlPanel


def build_parser() -> argparse.ArgumentParser:
    """Build the argparse parser with every supported flag."""
    parser = argparse.ArgumentParser(
        prog="break-timer",
        description="An hourly, attention-grabbing break reminder for desk workers.",
    )
    parser.add_argument("--version", action="version", version=f"break-timer {__version__}")
    parser.add_argument("--config", metavar="PATH", help="path to config.json (created if missing)")
    parser.add_argument(
        "--test", action="store_true", help="trigger one break alert immediately and exit"
    )
    overrides = parser.add_argument_group("configuration overrides")
    overrides.add_argument("--start", metavar="HH:MM", dest="start_time")
    overrides.add_argument("--end", metavar="HH:MM", dest="end_time")
    overrides.add_argument("--interval", metavar="MIN", type=int, dest="interval_min")
    overrides.add_argument("--break-min", metavar="MIN", type=int, dest="break_min")
    overrides.add_argument("--snooze", metavar="MIN", type=int, dest="snooze_min")
    overrides.add_argument("--max-snoozes", metavar="N", type=int, dest="max_snoozes")
    overrides.add_argument("--workdays", metavar="Sun-Thu", help="e.g. Sun-Thu or Mon-Fri")
    overrides.add_argument("--lunch", metavar="13:00-14:00", help="lunch window")
    overrides.add_argument("--no-sound", action="store_true", help="mute the alert beep")
    overrides.add_argument(
        "--windowed", action="store_true", help="use a large window instead of fullscreen"
    )
    parser.add_argument(
        "--minimized", action="store_true", help="start with the control panel minimised"
    )
    return parser


def config_from_args(args: argparse.Namespace) -> Config:
    """Load the config file and apply CLI overrides on top of it."""
    config = load_config(args.config)
    overrides: dict[str, Any] = {}
    if args.start_time:
        overrides["start_time"] = parse_time(args.start_time, field="START_TIME")
    if args.end_time:
        overrides["end_time"] = parse_time(args.end_time, field="END_TIME")
    if args.interval_min is not None:
        overrides["interval_min"] = args.interval_min
    if args.break_min is not None:
        overrides["break_min"] = args.break_min
    if args.snooze_min is not None:
        overrides["snooze_min"] = args.snooze_min
    if args.max_snoozes is not None:
        overrides["max_snoozes"] = args.max_snoozes
    if args.workdays:
        overrides["workdays"] = args.workdays
    if args.lunch:
        try:
            lunch_start, lunch_end = args.lunch.split("-", 1)
        except ValueError as exc:
            raise ConfigError("--lunch: expected HH:MM-HH:MM") from exc
        overrides["lunch_start"] = parse_time(lunch_start, field="LUNCH_START")
        overrides["lunch_end"] = parse_time(lunch_end, field="LUNCH_END")
    if args.no_sound:
        overrides["sound_on"] = False
    if args.windowed:
        overrides["fullscreen"] = False
    return config.with_overrides(**overrides)


class BreakTimerApp:
    """Glue between the Tk main loop, the scheduler and the overlay."""

    TICK_MS = 500

    def __init__(self, root: tk.Tk, config: Config) -> None:
        self.root = root
        self.config = config
        self.scheduler = Scheduler(config)
        self.logger = CsvLogger()
        self.sound = SoundPlayer(enabled=config.sound_on)

        self._stopped = False
        self._paused = False
        self._paused_until: datetime | None = None
        self._counters = {"reminded": 0, "taken": 0, "snoozed": 0, "skipped": 0}
        self._day = self.scheduler.now().date()
        self._summary_done = False

        self.panel = ControlPanel(
            root,
            config,
            on_toggle_pause=self.toggle_pause,
            on_meeting=self.meeting_mode,
            on_quit=self.request_quit,
        )
        self.overlay = BreakOverlay(
            root,
            config,
            self.sound,
            on_taken=self._on_taken,
            on_snoozed=self._on_snoozed,
            on_skipped=self._on_skipped,
            on_finished=self._on_finished,
            on_emergency_exit=self.emergency_exit,
        )

        self._snoozes_left = config.max_snoozes
        self._pending: datetime | None = self.scheduler.next_reminder()
        self.logger.log(
            "start",
            f"{format_time(config.start_time)}-{format_time(config.end_time)} "
            f"every {config.interval_min} min, workdays {'/'.join(config.weekday_names())}",
        )
        root.protocol("WM_DELETE_WINDOW", self.hide_window)
        root.after(self.TICK_MS, self._tick)

    # -- main loop --------------------------------------------------------- #
    def run(self) -> None:
        """Start the Tk main loop."""
        self.root.mainloop()

    def _tick(self) -> None:
        if self._stopped:
            return
        now = self.scheduler.now()
        self._roll_day(now)
        self._expire_pause(now)
        self._maybe_fire(now)
        self._maybe_summary(now)
        self._refresh_panel(now)
        if not self._stopped:
            self.root.after(self.TICK_MS, self._tick)

    # -- state helpers ----------------------------------------------------- #
    def _roll_day(self, now: datetime) -> None:
        if now.date() == self._day:
            return
        self._day = now.date()
        self._counters = {"reminded": 0, "taken": 0, "snoozed": 0, "skipped": 0}
        self._summary_done = False

    def _expire_pause(self, now: datetime) -> None:
        if self._paused_until is not None and now >= self._paused_until:
            self._paused = False
            self._paused_until = None
            self._pending = self.scheduler.next_reminder(now)
            self.logger.log("resume", "meeting mode ended")

    def _maybe_fire(self, now: datetime) -> None:
        if self._paused or self.overlay.active or self._pending is None:
            return
        if now >= self._pending:
            self.fire_now()

    def _maybe_summary(self, now: datetime) -> None:
        if self._summary_done or not self.scheduler.is_workday(now.date()):
            return
        if now.time() < self.config.end_time:
            return
        self._summary_done = True
        total = self._counters["reminded"]
        taken = self._counters["taken"]
        self.logger.log(
            "summary",
            f"breaks taken {taken}/{total}, snoozed {self._counters['snoozed']}, "
            f"skipped {self._counters['skipped']}",
        )
        self.panel.set_state(f"Today: {taken}/{total} breaks taken")

    def _refresh_panel(self, now: datetime) -> None:
        if self._paused:
            until = self._paused_until
            state = "Paused" if until is None else f"Meeting mode until {until:%H:%M}"
            self.panel.update_status("--:--", "--:--:--", state, paused=True)
            return
        pending = self._pending
        if pending is None:
            self.panel.update_status("--:--", "--:--:--", "No reminder scheduled", paused=False)
            return
        if self.overlay.active:
            state = "Break on screen"
        elif self.scheduler.in_active_window(now):
            state = "Active - next break soon"
        else:
            state = "Idle - outside working hours"
        self.panel.update_status(
            pending.strftime("%H:%M"),
            self._format_delta(pending - now),
            state,
            paused=False,
        )

    @staticmethod
    def _format_delta(delta: timedelta) -> str:
        seconds = max(0, int(delta.total_seconds()))
        return f"{seconds // 3600:02d}:{seconds % 3600 // 60:02d}:{seconds % 60:02d}"

    # -- actions ----------------------------------------------------------- #
    def fire_now(self) -> None:
        """Show the alert right now (used by the schedule and by ``--test``)."""
        if self.overlay.active:
            return
        self._snoozes_left = self.config.max_snoozes
        self._pending = None
        self._counters["reminded"] += 1
        self.logger.log("reminder", "alert shown")
        self.overlay.show(self._snoozes_left)

    def hide_window(self) -> None:
        """Minimise the control panel instead of quitting; Quit really exits."""
        self.panel.save_position()
        self.logger.log("hidden", "panel minimised")
        with contextlib.suppress(tk.TclError):
            self.root.iconify()

    def toggle_pause(self) -> None:
        """Pause or resume the schedule from the control panel."""
        self._paused = not self._paused
        self._paused_until = None
        if self._paused:
            self._pending = None
            self.logger.log("pause", "manual")
        else:
            self._pending = self.scheduler.next_reminder()
            self.logger.log("resume", "manual")
        self._refresh_panel(self.scheduler.now())

    def meeting_mode(self, minutes: int) -> None:
        """Silence reminders for ``minutes`` minutes."""
        now = self.scheduler.now()
        self._paused = True
        self._paused_until = now + timedelta(minutes=minutes)
        self._pending = None
        self.logger.log("meeting_mode", f"paused for {minutes} min")
        self._refresh_panel(now)

    def request_quit(self) -> None:
        """Ask before stopping the timer, so a stray click cannot kill it."""
        answer = messagebox.askyesno(
            "break-timer",
            "Stop the break timer?\n\nNo reminders will fire until you start it again.",
            parent=self.root,
        )
        if not answer:
            self.logger.log("quit_cancelled", "user kept the timer running")
            return
        self.quit()

    def quit(self) -> None:
        """Log and close the application."""
        if self._stopped:
            return
        self._stopped = True
        self.logger.log("quit", "")
        self.overlay.close()
        with contextlib.suppress(tk.TclError):  # already destroyed
            self.root.destroy()

    # -- overlay callbacks -------------------------------------------------- #
    def _on_taken(self) -> None:
        self._counters["taken"] += 1
        self.logger.log("taken", f"{self.config.break_min} min break started")

    def _on_snoozed(self) -> None:
        self._counters["snoozed"] += 1
        self._snoozes_left = max(0, self._snoozes_left - 1)
        self._pending = self.scheduler.now() + timedelta(minutes=self.config.snooze_min)
        self.logger.log("snoozed", f"{self.config.snooze_min} min, {self._snoozes_left} left")

    def _on_skipped(self) -> None:
        self._counters["skipped"] += 1
        self._pending = self.scheduler.next_reminder()
        self.logger.log("skipped", "")

    def _on_finished(self) -> None:
        self._pending = self.scheduler.next_reminder()
        self.logger.log("back_to_work", "break finished")

    def emergency_exit(self) -> None:
        """Escape held for three seconds inside the overlay."""
        self.logger.log("emergency_exit", "Esc held 3 s")
        self.quit()


def main(argv: list[str] | None = None) -> int:
    """Program entry point; returns a process exit code."""
    args = build_parser().parse_args(argv)
    try:
        config = config_from_args(args)
    except ConfigError as exc:
        print(f"break-timer: {exc}", file=sys.stderr)
        return 2

    try:
        root = tk.Tk()
    except tk.TclError as exc:
        print(f"break-timer: cannot open a display ({exc})", file=sys.stderr)
        return 1

    app = BreakTimerApp(root, config)
    if args.test:
        root.after(400, app.fire_now)
    if args.minimized:
        root.after(200, app.hide_window)
    app.run()
    return 0


if __name__ == "__main__":  # pragma: no cover - script entry
    raise SystemExit(main())
