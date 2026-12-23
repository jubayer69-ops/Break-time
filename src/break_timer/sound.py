"""Sound output that never crashes the app and never blocks the Tk main loop.

Windows uses ``winsound`` (a real beep through the PC speaker / audio device).
Other platforms fall back to the terminal bell, and to a system sound player
when one happens to be available.  Every path is best-effort: if audio is
unavailable the app simply continues silently.
"""

from __future__ import annotations

import contextlib
import shutil
import subprocess
import sys
import threading

try:  # Windows only
    import winsound
except ImportError:  # pragma: no cover - non-Windows
    winsound = None  # type: ignore[assignment]

ALERT_FREQUENCY = 880
ALERT_DURATION_MS = 220
ALERT_GAP_S = 0.45


class SoundPlayer:
    """Play a repeating alert beep and a soft closing chime."""

    def __init__(self, enabled: bool = True) -> None:
        self._enabled = enabled
        self._halt = threading.Event()
        self._thread: threading.Thread | None = None
        self._lock = threading.Lock()

    # -- public API ------------------------------------------------------- #
    @property
    def enabled(self) -> bool:
        """True when sound was requested through the configuration."""
        return self._enabled

    @property
    def available(self) -> bool:
        """True when at least one playback mechanism exists."""
        return winsound is not None or _has_terminal() or _player_command() is not None

    def start_alert(self) -> None:
        """Start the repeating beep in a daemon thread (idempotent)."""
        if not self._enabled:
            return
        self.stop()
        self._halt = threading.Event()
        self._thread = threading.Thread(
            target=self._alert_loop, name="break-timer-beep", daemon=True
        )
        self._thread.start()

    def stop(self) -> None:
        """Stop the repeating beep if it is running."""
        with self._lock:
            thread = self._thread
            self._thread = None
        self._halt.set()
        if thread is not None and thread.is_alive():
            thread.join(timeout=1.0)

    def chime(self) -> None:
        """Play a short, soft "back to work" chime."""
        if not self._enabled:
            return
        if winsound is not None:
            try:
                for frequency in (660, 880, 1046):
                    winsound.Beep(frequency, 180)
                return
            except RuntimeError:
                self._fallback_beep()
                return
        self._fallback_beep()

    # -- internals -------------------------------------------------------- #
    def _alert_loop(self) -> None:
        while not self._halt.is_set():
            self._beep_once()
            if self._halt.wait(ALERT_GAP_S):
                break

    def _beep_once(self) -> None:
        if winsound is not None:
            try:
                winsound.Beep(ALERT_FREQUENCY, ALERT_DURATION_MS)
                return
            except RuntimeError:
                try:
                    winsound.MessageBeep(winsound.MB_ICONEXCLAMATION)
                    return
                except Exception:  # pragma: no cover - extremely unlikely
                    pass
        self._fallback_beep()

    def _fallback_beep(self) -> None:
        """Terminal bell plus a best-effort system sound on macOS/Linux."""
        if _has_terminal():
            try:
                sys.stderr.write("\a")
                sys.stderr.flush()
            except Exception:  # pragma: no cover - closed stderr
                pass
        command = _player_command()
        if command:
            with contextlib.suppress(OSError, subprocess.SubprocessError):
                subprocess.run(command, check=False, timeout=2, capture_output=True)


def _has_terminal() -> bool:
    return sys.stderr is not None


def _player_command() -> list[str] | None:
    """Return a command that plays the system alert sound, if one exists."""
    if sys.platform == "darwin" and shutil.which("afplay"):
        return ["afplay", "/System/Library/Sounds/Glass.aiff"]
    if sys.platform.startswith("linux"):
        for player, sound in (
            ("canberra-gtk-play", None),
            ("paplay", "/usr/share/sounds/freedesktop/stereo/bell.oga"),
        ):
            if shutil.which(player):
                return [player, "--id=bell"] if sound is None else [player, sound]
    return None
