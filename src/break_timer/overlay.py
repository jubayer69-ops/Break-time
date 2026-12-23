"""Full-screen, always-on-top break overlay with blinking, sound and countdown.

The overlay is a thin Tk layer: it owns no scheduling logic, it only reacts to
``show()`` and reports what the user did through callbacks.  Everything runs on
the Tk main loop via ``after()``; the repeating beep lives in its own daemon
thread inside :mod:`break_timer.sound`.
"""

from __future__ import annotations

import contextlib
import sys
import time as _time
import tkinter as tk
from collections.abc import Callable
from dataclasses import dataclass

from .config import Config
from .sound import SoundPlayer
from .tips import TipRotator

BLINK_INTERVAL_S = 0.5
TICK_MS = 100
ESC_HOLD_SECONDS = 3.0
BACK_TO_WORK_SECONDS = 2.5

COLOR_ON = "#c62828"
COLOR_DARK = "#2a0606"
TEXT_COLOR = "#fff8e1"
COUNTDOWN_COLOR = "#fff59d"
BUTTON_BG = "#ffe082"
BUTTON_FG = "#3e2723"

PHASE_IDLE = "idle"
PHASE_ALERTING = "alerting"
PHASE_BREAKING = "breaking"
PHASE_FINISHED = "finished"


@dataclass(frozen=True)
class Monitor:
    """A screen rectangle in Tk's coordinate space."""

    x: int
    y: int
    width: int
    height: int


def _windows_monitors() -> list[Monitor]:
    """Enumerate monitors on Windows via the Win32 API (best effort)."""
    try:
        import ctypes
        from ctypes import wintypes

        found: list[Monitor] = []

        def _callback(handle, hdc, rect, data):  # noqa: ANN001 - ctypes callback
            box = rect.contents
            found.append(
                Monitor(
                    x=int(box.left),
                    y=int(box.top),
                    width=int(box.right - box.left),
                    height=int(box.bottom - box.top),
                )
            )
            return 1

        proc = ctypes.WINFUNCTYPE(
            ctypes.c_int,
            wintypes.HMONITOR,
            wintypes.HDC,
            ctypes.POINTER(wintypes.RECT),
            wintypes.LPARAM,
        )(_callback)
        ctypes.windll.user32.EnumDisplayMonitors(0, 0, proc, 0)
        return found
    except Exception:  # pragma: no cover - any Win32 hiccup falls back below
        return []


def enumerate_monitors(root: tk.Misc) -> list[Monitor]:
    """Return every monitor, falling back to the single Tk screen.

    Tk reports sizes in logical pixels, the Win32 API in physical pixels, so the
    rectangles are rescaled when the two disagree (per-monitor DPI scaling).
    Any failure degrades to one full-screen overlay instead of crashing.
    """
    try:
        width = int(root.winfo_screenwidth())
        height = int(root.winfo_screenheight())
    except tk.TclError:  # pragma: no cover - no display
        return [Monitor(0, 0, 1024, 768)]

    fallback = [Monitor(0, 0, width, height)]
    if not sys.platform.startswith("win"):
        return fallback

    monitors = _windows_monitors()
    if not monitors:
        return fallback

    primary = max(monitors, key=lambda m: m.width * m.height)
    scale = width / primary.width if primary.width else 1.0
    if not 0.5 <= scale <= 2.0:
        scale = 1.0
    if abs(scale - 1.0) > 0.01:
        monitors = [
            Monitor(
                x=round(m.x * scale),
                y=round(m.y * scale),
                width=round(m.width * scale),
                height=round(m.height * scale),
            )
            for m in monitors
        ]
    return monitors or fallback


class OverlayWindow(tk.Toplevel):
    """One borderless, always-on-top overlay window on one monitor."""

    def __init__(
        self,
        master: tk.Misc,
        monitor: Monitor,
        *,
        on_take: Callable[[], None],
        on_snooze: Callable[[], None],
        on_skip: Callable[[], None],
        on_escape_down: Callable[[], None],
        on_escape_up: Callable[[], None],
        snooze_label: str = "Snooze 5 min",
        fullscreen: bool = True,
    ) -> None:
        super().__init__(master)
        self._monitor = monitor
        self._snooze_label = snooze_label
        self._on_take = on_take
        self._on_snooze = on_snooze
        self._on_skip = on_skip
        self.withdraw()

        self.overrideredirect(True)
        self.configure(bg=COLOR_ON)
        with contextlib.suppress(tk.TclError):  # some WMs ignore -topmost
            self.attributes("-topmost", True)

        if fullscreen:
            width, height = monitor.width, monitor.height
            geometry = f"{width}x{height}+{monitor.x}+{monitor.y}"
        else:
            width = min(900, max(560, monitor.width - 80))
            height = min(560, max(420, monitor.height - 80))
            geometry = (
                f"{width}x{height}"
                f"+{monitor.x + (monitor.width - width) // 2}"
                f"+{monitor.y + (monitor.height - height) // 2}"
            )
        self.geometry(geometry)

        # Alt+F4 and the window close button are swallowed on purpose: Esc held
        # for three seconds is the documented emergency exit.
        for sequence in ("<Alt-F4>", "<Alt-KeyPress-F4>", "<Command-q>", "<Command-w>"):
            self.bind(sequence, self._swallow)
        self.protocol("WM_DELETE_WINDOW", self._swallow)
        self.bind("<KeyPress-Escape>", lambda _event: on_escape_down())
        self.bind("<KeyRelease-Escape>", lambda _event: on_escape_up())

        self._build(width, height)

    # -- construction ------------------------------------------------------ #
    def _build(self, width: int, height: int) -> None:
        scale = max(0.6, min(width / 1100, height / 700))
        pad = int(10 * scale)
        wrap = int(width * 0.86)

        self._title = tk.Label(
            self,
            text="BREAK TIME!",
            font=("Helvetica", int(52 * scale), "bold"),
            fg=TEXT_COLOR,
            bg=COLOR_ON,
        )
        self._title.pack(side="top", pady=(int(60 * scale), pad))

        self._subtitle = tk.Label(
            self,
            text="Stand up, walk, stretch, drink water",
            font=("Helvetica", int(24 * scale)),
            fg=TEXT_COLOR,
            bg=COLOR_ON,
        )
        self._subtitle.pack(side="top", pady=pad)

        self._countdown = tk.Label(
            self,
            text="5:00",
            font=("Courier New", int(86 * scale), "bold"),
            fg=COUNTDOWN_COLOR,
            bg=COLOR_ON,
        )
        self._countdown.pack(side="top", pady=(int(16 * scale), pad))

        self._tip = tk.Label(
            self,
            text="",
            font=("Helvetica", int(22 * scale)),
            fg=TEXT_COLOR,
            bg=COLOR_ON,
            wraplength=wrap,
            justify="center",
        )
        self._tip.pack(side="top", pady=pad)

        self._extra = tk.Label(
            self,
            text="",
            font=("Helvetica", int(19 * scale)),
            fg=COUNTDOWN_COLOR,
            bg=COLOR_ON,
            wraplength=wrap,
            justify="center",
        )
        self._extra.pack(side="top", pady=pad)

        buttons = tk.Frame(self, bg=COLOR_ON)
        buttons.pack(side="top", pady=(int(28 * scale), 0))
        button_font = ("Helvetica", int(17 * scale), "bold")
        self._buttons: dict[str, tk.Button] = {}
        for key, text, command in (
            ("take", "I'm taking my break", self._on_take),
            ("snooze", self._snooze_label, self._on_snooze),
            ("skip", "Skip this one", self._on_skip),
        ):
            button = tk.Button(
                buttons,
                text=text,
                font=button_font,
                bg=BUTTON_BG,
                fg=BUTTON_FG,
                activebackground="#ffd54f",
                relief="flat",
                padx=int(18 * scale),
                pady=int(10 * scale),
                command=command,
            )
            button.pack(side="left", padx=int(12 * scale))
            self._buttons[key] = button

        self._hint = tk.Label(
            self,
            text="Hold Esc for 3 seconds for the emergency exit",
            font=("Helvetica", int(12 * scale)),
            fg="#ffcdd2",
            bg=COLOR_ON,
        )
        self._hint.pack(side="bottom", pady=int(18 * scale))

    def _swallow(self, _event: object | None = None) -> str:
        """Block window-manager close shortcuts."""
        return "break"

    # -- content updates --------------------------------------------------- #
    def paint(self, background: str) -> None:
        """Repaint every widget with ``background`` (used for the blink)."""
        self.configure(bg=background)
        for widget in (
            self._title,
            self._subtitle,
            self._countdown,
            self._tip,
            self._extra,
            self._hint,
        ):
            widget.configure(bg=background)
        for widget in self._buttons.values():
            widget.master.configure(bg=background)

    def set_tip(self, tip_text: str, extra_text: str) -> None:
        """Show the rotating exercise tip plus the hydration/posture hint."""
        self._tip.configure(text=tip_text)
        self._extra.configure(text=extra_text)

    def set_countdown(self, text: str) -> None:
        """Update the big countdown label."""
        self._countdown.configure(text=text)

    def set_headline(self, title: str, subtitle: str) -> None:
        """Update the headline and the sub-line."""
        self._title.configure(text=title)
        self._subtitle.configure(text=subtitle)

    def set_snooze_enabled(self, enabled: bool, label: str) -> None:
        """Enable/disable the snooze button for the current alert."""
        button = self._buttons["snooze"]
        button.configure(
            text=label,
            state="normal" if enabled else "disabled",
            bg=BUTTON_BG if enabled else "#bdbdbd",
        )

    def take_focus(self) -> None:
        """Bring the overlay to the front and give it keyboard focus."""
        with contextlib.suppress(tk.TclError):  # window already gone
            self.deiconify()
            self.lift()
            self.focus_force()


class BreakOverlay:
    """Owns the alert lifecycle across every monitor."""

    def __init__(
        self,
        root: tk.Misc,
        config: Config,
        sound: SoundPlayer,
        *,
        on_taken: Callable[[], None],
        on_snoozed: Callable[[], None],
        on_skipped: Callable[[], None],
        on_finished: Callable[[], None],
        on_emergency_exit: Callable[[], None],
        rotator: TipRotator | None = None,
    ) -> None:
        self._root = root
        self._config = config
        self._sound = sound
        self._on_taken = on_taken
        self._on_snoozed = on_snoozed
        self._on_skipped = on_skipped
        self._on_finished = on_finished
        self._on_emergency_exit = on_emergency_exit
        self._rotator = rotator or TipRotator()

        self._phase = PHASE_IDLE
        self._windows: list[OverlayWindow] = []
        self._after_id: str | None = None
        self._deadline: float | None = None
        self._blink_dark = False
        self._last_blink = 0.0
        self._esc_down_at: float | None = None
        self._snoozes_left = 0

    # -- queries ----------------------------------------------------------- #
    @property
    def active(self) -> bool:
        """True while any overlay is on screen."""
        return self._phase != PHASE_IDLE

    @property
    def phase(self) -> str:
        """Current phase: ``idle``, ``alerting``, ``breaking`` or ``finished``."""
        return self._phase

    # -- public API -------------------------------------------------------- #
    def show(self, snoozes_left: int | None = None) -> None:
        """Show the alert on every monitor and start blinking and beeping."""
        if self._phase != PHASE_IDLE:
            return
        if snoozes_left is not None:
            self._snoozes_left = max(0, snoozes_left)
        self._esc_down_at = None
        self._blink_dark = False
        self._last_blink = _time.monotonic()

        tip, water, posture = self._rotator.next_tip()
        extra = water if posture is None else f"{water}\n{posture}"
        tip_text = f"{tip.title} - {tip.detail}"

        snooze_label = f"Snooze {self._config.snooze_min} min"
        for monitor in enumerate_monitors(self._root):
            window = OverlayWindow(
                self._root,
                monitor,
                on_take=self.take_break,
                on_snooze=self.snooze,
                on_skip=self.skip,
                on_escape_down=self._escape_down,
                on_escape_up=self._escape_up,
                snooze_label=snooze_label,
                fullscreen=self._config.fullscreen,
            )
            window.set_tip(tip_text, extra)
            window.set_countdown(self._format_seconds(self._config.break_min * 60))
            window.set_snooze_enabled(self._snoozes_left > 0, snooze_label)
            window.paint(COLOR_ON)
            self._windows.append(window)

        for window in self._windows:
            window.take_focus()

        self._phase = PHASE_ALERTING
        self._sound.start_alert()
        self._schedule()

    def take_break(self) -> None:
        """User accepted the break: stop blink/sound and start the countdown."""
        if self._phase != PHASE_ALERTING:
            return
        self._sound.stop()
        self._phase = PHASE_BREAKING
        self._deadline = _time.monotonic() + self._config.break_min * 60
        total = self._format_seconds(self._config.break_min * 60)
        for window in self._windows:
            window.paint(COLOR_DARK)
            window.set_headline("Enjoy your break", "Stand, walk, stretch, sip water")
            window.set_countdown(total)
            window.set_snooze_enabled(False, "Snoozing closed")
        self._on_taken()

    def snooze(self) -> None:
        """Snooze the current alert when snoozes are still available."""
        if self._phase != PHASE_ALERTING or self._snoozes_left <= 0:
            return
        self._snoozes_left -= 1
        self.close()
        self._on_snoozed()

    def skip(self) -> None:
        """Skip this reminder entirely."""
        if self._phase != PHASE_ALERTING:
            return
        self.close()
        self._on_skipped()

    def close(self) -> None:
        """Tear the overlays down and return to idle."""
        if self._after_id is not None:
            with contextlib.suppress(tk.TclError):  # root already destroyed
                self._root.after_cancel(self._after_id)
            self._after_id = None
        self._sound.stop()
        for window in self._windows:
            with contextlib.suppress(tk.TclError):  # already destroyed
                window.destroy()
        self._windows = []
        self._phase = PHASE_IDLE
        self._deadline = None
        self._esc_down_at = None

    # -- internals --------------------------------------------------------- #
    def _schedule(self) -> None:
        self._after_id = self._root.after(TICK_MS, self._tick)

    def _tick(self) -> None:
        self._after_id = None
        if self._phase == PHASE_IDLE:
            return
        now = _time.monotonic()

        if self._check_emergency_exit(now):
            return

        if self._phase == PHASE_ALERTING:
            if now - self._last_blink >= BLINK_INTERVAL_S:
                self._blink_dark = not self._blink_dark
                self._last_blink = now
                colour = COLOR_DARK if self._blink_dark else COLOR_ON
                for window in self._windows:
                    window.paint(colour)
        elif self._phase == PHASE_BREAKING and self._deadline is not None:
            remaining = max(0.0, self._deadline - now)
            for window in self._windows:
                window.set_countdown(self._format_seconds(remaining))
            if remaining <= 0:
                self._finish()
                return

        self._schedule()

    def _finish(self) -> None:
        """Countdown reached zero: chime, say goodbye and close."""
        self._phase = PHASE_FINISHED
        self._sound.chime()
        for window in self._windows:
            window.paint(COLOR_DARK)
            window.set_headline("Back to work!", "See you at the next reminder.")
            window.set_countdown("00:00")
        self._on_finished()
        self._after_id = self._root.after(int(BACK_TO_WORK_SECONDS * 1000), self.close)

    def _check_emergency_exit(self, now: float) -> bool:
        if self._esc_down_at is None or now - self._esc_down_at < ESC_HOLD_SECONDS:
            return False
        self.close()
        self._on_emergency_exit()
        return True

    def _escape_down(self) -> None:
        if self._esc_down_at is None:
            self._esc_down_at = _time.monotonic()

    def _escape_up(self) -> None:
        self._esc_down_at = None

    @staticmethod
    def _format_seconds(seconds: float) -> str:
        total = int(max(0.0, seconds))
        return f"{total // 60:02d}:{total % 60:02d}"
