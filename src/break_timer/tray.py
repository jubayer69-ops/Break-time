"""A tiny always-visible control window (the app's "tray").

A real system-tray icon would need a third-party dependency (``pystray``), and
this project intentionally ships with the standard library only, so the control
surface is a compact always-on-top window: next reminder, live countdown,
Pause/Resume, meeting mode and Quit.
"""

from __future__ import annotations

import contextlib
import tkinter as tk
from collections.abc import Callable

from .config import Config, format_time, load_state, save_state

BG = "#1f2430"
CARD = "#272d3b"
FG = "#e6edf3"
MUTED = "#9aa4b2"
ACCENT = "#4cc2ff"
DANGER = "#ef6f6c"

#: Panel size, and where it sits the very first time.
DEFAULT_SIZE = (448, 344)
DEFAULT_POSITION = (40, 40)


class ControlPanel:
    """Small Tk window that mirrors the timer state and offers the controls."""

    def __init__(
        self,
        root: tk.Tk,
        config: Config,
        *,
        on_toggle_pause: Callable[[], None],
        on_meeting: Callable[[int], None],
        on_quit: Callable[[], None],
    ) -> None:
        self._root = root
        self._config = config
        self._on_toggle_pause = on_toggle_pause
        self._on_meeting = on_meeting
        self._on_quit = on_quit
        self._paused = False
        self._save_job: str | None = None

        root.title("break-timer")
        root.configure(bg=BG)
        root.resizable(False, False)
        root.geometry(self._initial_geometry())
        with contextlib.suppress(tk.TclError):  # some WMs ignore -topmost
            root.attributes("-topmost", True)
        root.bind("<Configure>", self._on_configure)
        self._build()

    # -- window position memory ------------------------------------------- #
    def _initial_geometry(self) -> str:
        """Place the panel where it was last left, or at the default spot."""
        width, height = DEFAULT_SIZE
        state = load_state()
        x, y = state.get("window_x"), state.get("window_y")
        if not isinstance(x, int) or not isinstance(y, int):
            x, y = DEFAULT_POSITION
        max_x = max(0, self._root.winfo_screenwidth() - width)
        max_y = max(0, self._root.winfo_screenheight() - height)
        return f"{width}x{height}+{min(max(0, x), max_x)}+{min(max(0, y), max_y)}"

    def _on_configure(self, event: tk.Event) -> None:
        """Debounce geometry changes so dragging writes the file once."""
        if event.widget is not self._root:
            return
        if self._save_job is not None:
            with contextlib.suppress(tk.TclError):
                self._root.after_cancel(self._save_job)
        self._save_job = self._root.after(800, self.save_position)

    def save_position(self) -> None:
        """Remember where the user parked the window (ignored while iconic)."""
        self._save_job = None
        with contextlib.suppress(tk.TclError):
            if self._root.state() != "normal":
                return
            x, y = self._root.winfo_x(), self._root.winfo_y()
            if x < -10000 or y < -10000:  # Windows reports -32000 while iconic
                return
            save_state({"window_x": x, "window_y": y})

    # -- construction ------------------------------------------------------ #
    def _build(self) -> None:
        header = tk.Frame(self._root, bg=BG)
        header.pack(fill="x", padx=18, pady=(16, 4))
        tk.Label(
            header,
            text="break-timer",
            font=("Helvetica", 16, "bold"),
            fg=FG,
            bg=BG,
        ).pack(side="left")
        tk.Label(
            header,
            text=f"{format_time(self._config.start_time)}-{format_time(self._config.end_time)}",
            font=("Helvetica", 10),
            fg=MUTED,
            bg=BG,
        ).pack(side="right")

        card = tk.Frame(self._root, bg=CARD)
        card.pack(fill="x", padx=16, pady=8)
        tk.Label(card, text="NEXT BREAK", font=("Helvetica", 9, "bold"), fg=MUTED, bg=CARD).pack(
            anchor="w", padx=14, pady=(12, 0)
        )
        self._next_label = tk.Label(
            card, text="--:--", font=("Courier New", 20, "bold"), fg=FG, bg=CARD
        )
        self._next_label.pack(anchor="w", padx=14)
        self._countdown_label = tk.Label(
            card, text="in --:--:--", font=("Courier New", 13), fg=ACCENT, bg=CARD
        )
        self._countdown_label.pack(anchor="w", padx=14, pady=(0, 6))
        self._state_label = tk.Label(card, text="Active", font=("Helvetica", 10), fg=MUTED, bg=CARD)
        self._state_label.pack(anchor="w", padx=14, pady=(0, 12))

        buttons = tk.Frame(self._root, bg=BG)
        buttons.pack(fill="x", padx=16, pady=(4, 16))
        self._pause_button = self._button(buttons, "Pause", self._on_toggle_pause)
        self._pause_button.pack(side="left")
        self._button(buttons, "Meeting 30", lambda: self._on_meeting(30)).pack(side="left", padx=6)
        self._button(buttons, "Meeting 60", lambda: self._on_meeting(60)).pack(side="left")
        self._button(buttons, "Quit", self._on_quit, colour=DANGER).pack(side="right")

        tk.Label(
            self._root,
            text=f"Closing this window minimises it - Quit exits.\n"
            f"Break {self._config.break_min} min - snooze {self._config.snooze_min} "
            f"min x{self._config.max_snoozes}",
            font=("Helvetica", 9),
            fg=MUTED,
            bg=BG,
            justify="left",
        ).pack(anchor="w", padx=18, pady=(0, 10))

    def _button(
        self,
        parent: tk.Misc,
        text: str,
        command: Callable[[], None],
        colour: str = ACCENT,
    ) -> tk.Button:
        return tk.Button(
            parent,
            text=text,
            command=command,
            font=("Helvetica", 10, "bold"),
            bg=CARD,
            fg=colour,
            activebackground="#323a4b",
            activeforeground=colour,
            relief="flat",
            padx=10,
            pady=6,
            cursor="hand2",
        )

    # -- updates ----------------------------------------------------------- #
    def update_status(
        self, next_reminder: str, countdown: str, state: str, *, paused: bool
    ) -> None:
        """Refresh the three read-only labels."""
        self._next_label.configure(text=next_reminder)
        self._countdown_label.configure(text=f"in {countdown}")
        self._state_label.configure(text=state)
        if paused != self._paused:
            self._paused = paused
            self._pause_button.configure(text="Resume" if paused else "Pause")

    def set_state(self, text: str) -> None:
        """Show a one-off status message (daily summary, meeting mode, ...)."""
        self._state_label.configure(text=text)
