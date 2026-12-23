"""Unit tests for the pure scheduling logic (no GUI, no real clock)."""

from __future__ import annotations

from datetime import date, datetime, time

from break_timer.config import Config
from break_timer.scheduler import Scheduler

# 2024-01-01 is a Monday, which makes the weekday tests easy to read.
MONDAY = date(2024, 1, 1)
FRIDAY = date(2024, 1, 5)
SATURDAY = date(2024, 1, 6)
SUNDAY = date(2024, 1, 7)


def at(day: date, hour: int, minute: int = 0) -> datetime:
    return datetime.combine(day, time(hour, minute))


def default_scheduler() -> Scheduler:
    return Scheduler(Config())


def times_of(reminders: list[datetime]) -> list[str]:
    return [moment.strftime("%H:%M") for moment in reminders]


def test_default_schedule_matches_the_intended_pattern() -> None:
    """09:30 start + 60 min interval -> exactly the eight hourly reminders."""
    scheduler = default_scheduler()
    assert times_of(scheduler.reminders_for_day(MONDAY)) == [
        "10:30",
        "11:30",
        "12:30",
        "13:30",
        "14:30",
        "15:30",
        "16:30",
        "17:30",
    ]


def test_never_fires_at_end_time() -> None:
    """The active window is half-open: a reminder equal to END_TIME is dropped."""
    config = Config(start_time=time(9, 0), end_time=time(10, 0), interval_min=30)
    scheduler = Scheduler(config)
    assert times_of(scheduler.reminders_for_day(MONDAY)) == ["09:30"]


def test_midday_launch_picks_the_next_reminder() -> None:
    """Launching at 10:45 must schedule 11:30, not 10:30 and not 12:30."""
    scheduler = default_scheduler()
    assert scheduler.next_reminder(at(MONDAY, 10, 45)) == at(MONDAY, 11, 30)
    assert scheduler.next_reminder(at(MONDAY, 13, 59)) == at(MONDAY, 14, 30)


def test_exact_reminder_time_moves_to_the_following_one() -> None:
    """next_reminder() is strictly after "now", so an alert never fires twice."""
    scheduler = default_scheduler()
    assert scheduler.next_reminder(at(MONDAY, 10, 30)) == at(MONDAY, 11, 30)


def test_before_start_returns_the_first_reminder_of_the_day() -> None:
    scheduler = default_scheduler()
    assert scheduler.next_reminder(at(MONDAY, 8, 0)) == at(MONDAY, 10, 30)


def test_after_the_last_reminder_rolls_over_to_the_next_workday() -> None:
    scheduler = default_scheduler()
    # Monday is a workday, Tuesday too, so the next break is Tuesday 10:30.
    assert scheduler.next_reminder(at(MONDAY, 17, 45)) == at(date(2024, 1, 2), 10, 30)


def test_lunch_window_shifts_the_reminder() -> None:
    """A reminder inside lunch is shifted to LUNCH_END and never duplicated."""
    config = Config(lunch_start=time(13, 0), lunch_end=time(14, 0))
    scheduler = Scheduler(config)
    assert times_of(scheduler.reminders_for_day(MONDAY)) == [
        "10:30",
        "11:30",
        "12:30",
        "14:00",
        "14:30",
        "15:30",
        "16:30",
        "17:30",
    ]


def test_lunch_shift_that_lands_on_end_time_is_dropped() -> None:
    config = Config(
        start_time=time(9, 0),
        end_time=time(12, 0),
        interval_min=60,
        lunch_start=time(11, 0),
        lunch_end=time(12, 0),
    )
    scheduler = Scheduler(config)
    assert times_of(scheduler.reminders_for_day(MONDAY)) == ["10:00"]


def test_default_workdays_skip_friday_and_saturday() -> None:
    """Default workdays are Sun-Thu, so a Friday launch waits for Sunday."""
    scheduler = default_scheduler()
    assert scheduler.reminders_for_day(FRIDAY) == []
    assert scheduler.reminders_for_day(SATURDAY) == []
    assert scheduler.next_reminder(at(FRIDAY, 10, 0)) == at(SUNDAY, 10, 30)


def test_workday_checks() -> None:
    scheduler = default_scheduler()
    assert scheduler.is_workday(SUNDAY)
    assert scheduler.is_workday(MONDAY)
    assert not scheduler.is_workday(FRIDAY)
    assert not scheduler.is_workday(SATURDAY)


def test_custom_workdays_and_interval() -> None:
    config = Config(workdays=(0, 1, 2, 3, 4), interval_min=90)
    scheduler = Scheduler(config)
    assert scheduler.is_workday(FRIDAY)
    assert times_of(scheduler.reminders_for_day(MONDAY)) == [
        "11:00",
        "12:30",
        "14:00",
        "15:30",
        "17:00",
    ]


def test_in_active_window_boundaries() -> None:
    scheduler = default_scheduler()
    assert not scheduler.in_active_window(at(MONDAY, 9, 29))
    assert scheduler.in_active_window(at(MONDAY, 9, 30))
    assert scheduler.in_active_window(at(MONDAY, 17, 59))
    assert not scheduler.in_active_window(at(MONDAY, 18, 0))
    assert not scheduler.in_active_window(at(SATURDAY, 12, 0))


def test_injectable_clock_is_used() -> None:
    """The scheduler must never read the wall clock when a clock is injected."""
    frozen = at(MONDAY, 9, 45)
    scheduler = Scheduler(Config(), clock=lambda: frozen)
    assert scheduler.now() == frozen
    assert scheduler.next_reminder() == at(MONDAY, 10, 30)


def test_previous_reminder() -> None:
    scheduler = default_scheduler()
    assert scheduler.previous_reminder(at(MONDAY, 12, 45)) == at(MONDAY, 12, 30)
    # Before the first reminder of the day, the previous one is from Sunday.
    assert scheduler.previous_reminder(at(MONDAY, 9, 0)) == datetime(2023, 12, 31, 17, 30)


def test_lunch_window_detection() -> None:
    config = Config(lunch_start=time(13, 0), lunch_end=time(14, 0))
    scheduler = Scheduler(config)
    assert scheduler.is_lunch(at(MONDAY, 13, 0))
    assert scheduler.is_lunch(at(MONDAY, 13, 59))
    assert not scheduler.is_lunch(at(MONDAY, 14, 0))
    assert not Scheduler(Config()).config.has_lunch
