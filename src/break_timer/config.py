"""Configuration model, validation and persistence.

The configuration is a plain JSON file (``config.json``) that is created with
sensible defaults the first time the app runs.  Keys are upper case on disk so
they read like environment variables::

    {
      "START_TIME": "09:30",
      "END_TIME": "18:00",
      "INTERVAL_MIN": 60,
      "BREAK_MIN": 5,
      "SNOOZE_MIN": 5,
      "MAX_SNOOZES": 2,
      "WORKDAYS": "Sun-Thu",
      "LUNCH_START": "13:00",
      "LUNCH_END": "14:00",
      "SOUND_ON": true,
      "FULLSCREEN": true
    }
"""

from __future__ import annotations

import contextlib
import json
import os
import sys
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, replace
from datetime import time
from pathlib import Path
from typing import Any

APP_NAME = "break-timer"

#: Canonical weekday numbering used across the project (``date.weekday()``).
DAY_NAMES: tuple[str, ...] = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
_DAY_INDEX: dict[str, int] = {name.lower(): index for index, name in enumerate(DAY_NAMES)}

DEFAULT_WORKDAYS = "Sun-Thu"


class ConfigError(ValueError):
    """Raised when a configuration value cannot be parsed or is inconsistent."""


# --------------------------------------------------------------------------- #
# Locations
# --------------------------------------------------------------------------- #
def user_data_dir(app_name: str = APP_NAME) -> Path:
    """Return the per-user data directory used for the config file and logs.

    Nothing is ever written inside the repository or the install directory.
    """
    if sys.platform.startswith("win"):
        base = os.environ.get("APPDATA") or os.path.expanduser("~")
        return Path(base) / app_name
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / app_name
    base = os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share")
    return Path(base) / app_name


def default_config_path() -> Path:
    """Return the default location of ``config.json``."""
    return user_data_dir() / "config.json"


def state_path() -> Path:
    """Return the file that remembers small UI details (window position)."""
    return user_data_dir() / "state.json"


def log_dir() -> Path:
    """Return the directory that holds the activity CSV."""
    return user_data_dir()


# --------------------------------------------------------------------------- #
# Tiny parsers
# --------------------------------------------------------------------------- #
def parse_time(value: Any, *, field: str = "time") -> time | None:
    """Parse ``"HH:MM"`` (or ``"H:MM"``) into :class:`datetime.time`.

    ``None`` and the empty string map to ``None`` so optional settings such as
    the lunch window can be switched off.
    """
    if value is None or value == "":
        return None
    if isinstance(value, time):
        return value.replace(second=0, microsecond=0)
    try:
        hours_text, minutes_text = str(value).strip().split(":")
        return time(int(hours_text), int(minutes_text))
    except (TypeError, ValueError) as exc:
        raise ConfigError(f"{field}: expected 'HH:MM', got {value!r}") from exc


def format_time(value: time | None) -> str:
    """Format a :class:`datetime.time` back to ``"HH:MM"``."""
    if value is None:
        return ""
    return f"{value.hour:02d}:{value.minute:02d}"


def parse_weekday(token: str, *, field: str = "WORKDAYS") -> int:
    """Parse a weekday name (``"Mon"``, ``"sun"``) or index (``"0"``/``0``)."""
    text = str(token).strip()
    if text.lstrip("-").isdigit():
        index = int(text)
        if 0 <= index <= 6:
            return index
        raise ConfigError(f"{field}: weekday index out of range: {text}")
    key = text.lower()[:3]
    if key not in _DAY_INDEX:
        raise ConfigError(f"{field}: unknown weekday {token!r} (use Mon..Sun)")
    return _DAY_INDEX[key]


def parse_workdays(value: Any, *, field: str = "WORKDAYS") -> tuple[int, ...]:
    """Parse workdays from a list of names, ``"Sun-Thu"`` or ``"Sun,Mon,Wed"``.

    Ranges wrap around the week, so ``"Sun-Thu"`` means Sunday, Monday, Tuesday,
    Wednesday and Thursday.  The configured order is preserved and duplicates are
    dropped, so the value round-trips through ``config.json`` unchanged.
    """
    if value is None or value == "":
        raise ConfigError(f"{field}: at least one workday is required")
    if isinstance(value, bool):
        raise ConfigError(f"{field}: expected weekday names or indices")

    tokens: list[str] = []
    if isinstance(value, str):
        normalised = value.replace(";", ",").replace("|", ",")
        for chunk in normalised.split(","):
            chunk = chunk.strip()
            if not chunk:
                continue
            if "-" in chunk:
                start_text, end_text = chunk.split("-", 1)
                start = parse_weekday(start_text, field=field)
                end = parse_weekday(end_text, field=field)
                if start <= end:
                    tokens.extend(DAY_NAMES[i] for i in range(start, end + 1))
                else:  # wrapped range, e.g. Sun-Thu
                    tokens.extend(DAY_NAMES[i] for i in range(start, 7))
                    tokens.extend(DAY_NAMES[i] for i in range(0, end + 1))
            else:
                tokens.append(chunk)
    elif isinstance(value, Iterable):
        for item in value:
            tokens.append(str(item))
    else:  # pragma: no cover - defensive
        raise ConfigError(f"{field}: unsupported value {value!r}")

    days: list[int] = []
    for token in tokens:
        index = parse_weekday(token, field=field)
        if index not in days:  # keep the configured order, drop duplicates
            days.append(index)
    if not days:
        raise ConfigError(f"{field}: at least one workday is required")
    return tuple(days)


def _parse_int(value: Any, *, field: str, minimum: int, maximum: int | None = None) -> int:
    try:
        number = int(value)
    except (TypeError, ValueError) as exc:
        raise ConfigError(f"{field}: expected an integer, got {value!r}") from exc
    if number < minimum:
        raise ConfigError(f"{field}: must be >= {minimum}, got {number}")
    if maximum is not None and number > maximum:
        raise ConfigError(f"{field}: must be <= {maximum}, got {number}")
    return number


def _parse_bool(value: Any, *, field: str) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return bool(value)
    if isinstance(value, str):
        text = value.strip().lower()
        if text in {"true", "yes", "on", "1"}:
            return True
        if text in {"false", "no", "off", "0"}:
            return False
    raise ConfigError(f"{field}: expected true/false, got {value!r}")


# --------------------------------------------------------------------------- #
# Configuration object
# --------------------------------------------------------------------------- #
@dataclass
class Config:
    """Everything the app needs to schedule and present breaks.

    All fields are validated in :meth:`__post_init__`, so building a config via
    :func:`dataclasses.replace` (used for CLI overrides) is validated too.
    """

    start_time: time = time(9, 30)
    end_time: time = time(18, 0)
    interval_min: int = 60
    break_min: int = 5
    snooze_min: int = 5
    max_snoozes: int = 2
    workdays: tuple[int, ...] = (6, 0, 1, 2, 3)  # Sun..Thu
    lunch_start: time | None = None
    lunch_end: time | None = None
    sound_on: bool = True
    fullscreen: bool = True

    def __post_init__(self) -> None:
        if self.start_time >= self.end_time:
            raise ConfigError("START_TIME must be earlier than END_TIME")
        self.interval_min = _parse_int(
            self.interval_min, field="INTERVAL_MIN", minimum=1, maximum=1440
        )
        self.break_min = _parse_int(self.break_min, field="BREAK_MIN", minimum=1, maximum=120)
        self.snooze_min = _parse_int(self.snooze_min, field="SNOOZE_MIN", minimum=1, maximum=120)
        self.max_snoozes = _parse_int(self.max_snoozes, field="MAX_SNOOZES", minimum=0, maximum=10)
        self.workdays = parse_workdays(self.workdays)
        self.sound_on = _parse_bool(self.sound_on, field="SOUND_ON")
        self.fullscreen = _parse_bool(self.fullscreen, field="FULLSCREEN")
        if (self.lunch_start is None) != (self.lunch_end is None):
            raise ConfigError("LUNCH_START and LUNCH_END must be set together (or both empty)")
        if self.lunch_start is not None and self.lunch_end is not None:
            if self.lunch_start >= self.lunch_end:
                raise ConfigError("LUNCH_START must be earlier than LUNCH_END")
            if not (self.start_time <= self.lunch_start and self.lunch_end <= self.end_time):
                raise ConfigError("the lunch window must sit inside START_TIME..END_TIME")

    # -- helpers ---------------------------------------------------------- #
    @property
    def has_lunch(self) -> bool:
        """True when a lunch window is configured."""
        return self.lunch_start is not None and self.lunch_end is not None

    def weekday_names(self) -> list[str]:
        """Return the configured workdays as short names."""
        return [DAY_NAMES[day] for day in self.workdays]

    # -- serialisation ---------------------------------------------------- #
    def to_dict(self) -> dict[str, Any]:
        """Return the config as the flat upper-case mapping used on disk."""
        return {
            "START_TIME": format_time(self.start_time),
            "END_TIME": format_time(self.end_time),
            "INTERVAL_MIN": self.interval_min,
            "BREAK_MIN": self.break_min,
            "SNOOZE_MIN": self.snooze_min,
            "MAX_SNOOZES": self.max_snoozes,
            "WORKDAYS": self._workdays_text(),
            "LUNCH_START": format_time(self.lunch_start),
            "LUNCH_END": format_time(self.lunch_end),
            "SOUND_ON": self.sound_on,
            "FULLSCREEN": self.fullscreen,
        }

    def _workdays_text(self) -> str:
        """Render workdays as ``"Sun-Thu"`` when contiguous, else as a list."""
        names = self.weekday_names()
        indices = list(self.workdays)
        if len(indices) == 1:
            return names[0]
        contiguous = all(indices[i + 1] == (indices[i] + 1) % 7 for i in range(len(indices) - 1))
        if contiguous and indices[0] != indices[-1]:
            return f"{names[0]}-{names[-1]}"
        return ",".join(names)

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> Config:
        """Build a :class:`Config` from an on-disk mapping, tolerating gaps."""
        if not isinstance(data, Mapping):
            raise ConfigError("config file must contain a JSON object")
        defaults = cls()
        return cls(
            start_time=parse_time(
                data.get("START_TIME", format_time(defaults.start_time)), field="START_TIME"
            )
            or defaults.start_time,
            end_time=parse_time(
                data.get("END_TIME", format_time(defaults.end_time)), field="END_TIME"
            )
            or defaults.end_time,
            interval_min=_parse_int(
                data.get("INTERVAL_MIN", defaults.interval_min),
                field="INTERVAL_MIN",
                minimum=1,
                maximum=1440,
            ),
            break_min=_parse_int(
                data.get("BREAK_MIN", defaults.break_min), field="BREAK_MIN", minimum=1, maximum=120
            ),
            snooze_min=_parse_int(
                data.get("SNOOZE_MIN", defaults.snooze_min),
                field="SNOOZE_MIN",
                minimum=1,
                maximum=120,
            ),
            max_snoozes=_parse_int(
                data.get("MAX_SNOOZES", defaults.max_snoozes),
                field="MAX_SNOOZES",
                minimum=0,
                maximum=10,
            ),
            workdays=parse_workdays(data.get("WORKDAYS", defaults.workdays)),
            lunch_start=parse_time(data.get("LUNCH_START"), field="LUNCH_START"),
            lunch_end=parse_time(data.get("LUNCH_END"), field="LUNCH_END"),
            sound_on=_parse_bool(data.get("SOUND_ON", defaults.sound_on), field="SOUND_ON"),
            fullscreen=_parse_bool(data.get("FULLSCREEN", defaults.fullscreen), field="FULLSCREEN"),
        )

    def with_overrides(self, **overrides: Any) -> Config:
        """Return a copy with ``overrides`` applied and re-validated."""
        clean = {key: value for key, value in overrides.items() if value is not None}
        if not clean:
            return self
        return replace(self, **clean)


# --------------------------------------------------------------------------- #
# File helpers
# --------------------------------------------------------------------------- #
def save_config(config: Config, path: Path | str | None = None) -> Path:
    """Write ``config`` as JSON to ``path`` (creating parent folders)."""
    target = Path(path) if path is not None else default_config_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(config.to_dict(), indent=2) + "\n", encoding="utf-8")
    return target


def load_state(path: Path | str | None = None) -> dict[str, Any]:
    """Read the UI state file; a missing or broken file is an empty state."""
    target = Path(path) if path is not None else state_path()
    try:
        raw = json.loads(target.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return dict(raw) if isinstance(raw, dict) else {}


def save_state(state: Mapping[str, Any], path: Path | str | None = None) -> None:
    """Persist the UI state, staying silent when the disk is read-only."""
    target = Path(path) if path is not None else state_path()
    with contextlib.suppress(OSError):
        target.parent.mkdir(parents=True, exist_ok=True)
        payload = json.dumps(dict(state), indent=2) + "\n"
        target.write_text(payload, encoding="utf-8")


def load_config(path: Path | str | None = None) -> Config:
    """Load the config file, creating it with defaults when it does not exist."""
    target = Path(path) if path is not None else default_config_path()
    if not target.exists():
        config = Config()
        # A read-only location must not prevent the app from starting.
        with contextlib.suppress(OSError):
            save_config(config, target)
        return config
    try:
        raw = json.loads(target.read_text(encoding="utf-8"))
    except OSError as exc:
        raise ConfigError(f"cannot read {target}: {exc}") from exc
    except json.JSONDecodeError as exc:
        raise ConfigError(f"{target} is not valid JSON: {exc}") from exc
    return Config.from_dict(raw)
