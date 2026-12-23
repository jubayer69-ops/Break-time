"""Unit tests for configuration parsing, validation and persistence."""

from __future__ import annotations

import json
from datetime import time
from pathlib import Path

import pytest

from break_timer.config import (
    Config,
    ConfigError,
    default_config_path,
    format_time,
    load_config,
    load_state,
    parse_time,
    parse_workdays,
    save_config,
    save_state,
    state_path,
    user_data_dir,
)


def test_parse_time_accepts_hh_mm_and_blank() -> None:
    assert parse_time("09:30") == time(9, 30)
    assert parse_time("9:05") == time(9, 5)
    assert parse_time("") is None
    assert parse_time(None) is None


@pytest.mark.parametrize("bad", ["9h30", "09:75", "abc", "09:30:15:00"])
def test_parse_time_rejects_garbage(bad: str) -> None:
    with pytest.raises(ConfigError):
        parse_time(bad)


def test_format_time_round_trip() -> None:
    assert format_time(time(9, 30)) == "09:30"
    assert format_time(time(18, 0)) == "18:00"
    assert format_time(None) == ""


def test_parse_workdays_range_and_list() -> None:
    assert parse_workdays("Sun-Thu") == (6, 0, 1, 2, 3)
    assert parse_workdays("Mon-Fri") == (0, 1, 2, 3, 4)
    assert parse_workdays("Mon,Wed,Fri") == (0, 2, 4)
    assert parse_workdays(["Sun", "Mon"]) == (6, 0)
    assert parse_workdays([6, 0]) == (6, 0)


def test_parse_workdays_rejects_unknown_names() -> None:
    with pytest.raises(ConfigError):
        parse_workdays("Funday")
    with pytest.raises(ConfigError):
        parse_workdays("")


def test_defaults_are_valid_and_sane() -> None:
    config = Config()
    assert config.start_time == time(9, 30)
    assert config.end_time == time(18, 0)
    assert config.interval_min == 60
    assert config.break_min == 5
    assert config.snooze_min == 5
    assert config.max_snoozes == 2
    assert config.weekday_names() == ["Sun", "Mon", "Tue", "Wed", "Thu"]
    assert config.sound_on is True
    assert config.fullscreen is True
    assert config.has_lunch is False


def test_end_before_start_is_rejected() -> None:
    with pytest.raises(ConfigError):
        Config(start_time=time(18, 0), end_time=time(9, 30))


def test_lunch_must_be_inside_the_working_window() -> None:
    with pytest.raises(ConfigError):
        Config(lunch_start=time(8, 0), lunch_end=time(9, 0))
    with pytest.raises(ConfigError):
        Config(lunch_start=time(13, 0))  # half a lunch window


def test_invalid_numbers_are_rejected() -> None:
    with pytest.raises(ConfigError):
        Config(interval_min=0)
    with pytest.raises(ConfigError):
        Config(break_min=0)
    with pytest.raises(ConfigError):
        Config(max_snoozes=-1)


def test_first_run_creates_the_config_file(tmp_path: Path) -> None:
    target = tmp_path / "config.json"
    config = load_config(target)
    assert target.exists()
    payload = json.loads(target.read_text(encoding="utf-8"))
    assert payload["START_TIME"] == "09:30"
    assert payload["END_TIME"] == "18:00"
    assert payload["INTERVAL_MIN"] == 60
    assert payload["SNOOZE_MIN"] == 5
    assert payload["MAX_SNOOZES"] == 2
    assert payload["WORKDAYS"] == "Sun-Thu"
    assert payload["SOUND_ON"] is True
    assert payload["FULLSCREEN"] is True
    assert config == Config()


def test_save_and_load_round_trip(tmp_path: Path) -> None:
    path = tmp_path / "config.json"
    original = Config(
        start_time=time(10, 0),
        end_time=time(19, 0),
        interval_min=45,
        break_min=10,
        snooze_min=3,
        max_snoozes=1,
        workdays=(0, 1, 2, 3, 4),
        lunch_start=time(13, 0),
        lunch_end=time(14, 0),
        sound_on=False,
        fullscreen=False,
    )
    save_config(original, path)
    assert load_config(path) == original


def test_partial_config_fills_in_defaults(tmp_path: Path) -> None:
    path = tmp_path / "config.json"
    path.write_text(json.dumps({"INTERVAL_MIN": 30}), encoding="utf-8")
    config = load_config(path)
    assert config.interval_min == 30
    assert config.start_time == time(9, 30)


def test_broken_json_raises_config_error(tmp_path: Path) -> None:
    path = tmp_path / "config.json"
    path.write_text("{not json", encoding="utf-8")
    with pytest.raises(ConfigError):
        load_config(path)


def test_unknown_keys_are_ignored(tmp_path: Path) -> None:
    path = tmp_path / "config.json"
    path.write_text(json.dumps({"INTERVAL_MIN": 60, "THEME": "dark"}), encoding="utf-8")
    assert load_config(path).interval_min == 60


def test_with_overrides_revalidates() -> None:
    config = Config()
    updated = config.with_overrides(interval_min=30, start_time=time(8, 0))
    assert updated.interval_min == 30
    assert updated.start_time == time(8, 0)
    assert config.interval_min == 60  # original untouched
    assert config.with_overrides(interval_min=None) is config
    with pytest.raises(ConfigError):
        config.with_overrides(start_time=time(20, 0))


def test_user_data_dir_is_outside_the_repository() -> None:
    path = user_data_dir()
    assert path.is_absolute()
    assert "break-timer" in str(path)
    assert default_config_path().name == "config.json"


def test_state_round_trip(tmp_path: Path) -> None:
    """The remembered window position survives a restart."""
    path = tmp_path / "state.json"
    save_state({"window_x": 312, "window_y": 208}, path)
    assert load_state(path) == {"window_x": 312, "window_y": 208}


def test_state_missing_blank_or_broken_is_empty(tmp_path: Path) -> None:
    """A missing, corrupt or wrongly-typed state file must never raise."""
    path = tmp_path / "state.json"
    assert load_state(path) == {}
    path.write_text("{oops", encoding="utf-8")
    assert load_state(path) == {}
    path.write_text("[1, 2, 3]", encoding="utf-8")
    assert load_state(path) == {}


def test_state_path_lives_beside_the_config() -> None:
    assert state_path().name == "state.json"
    assert state_path().parent == user_data_dir()
