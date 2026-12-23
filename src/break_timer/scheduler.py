"""Reminder scheduling - pure logic, no GUI, fully unit-testable.

Rules implemented here:

* Reminders are derived from ``START_TIME`` and ``INTERVAL_MIN``: with a 09:30
  start and a 60 minute interval they land on 10:30, 11:30, ... and never on
  ``END_TIME`` itself (the active window is half-open: start <= t < end).
* Only configured ``WORKDAYS`` produce reminders.
* A reminder that falls inside the (optional) lunch window is *shifted* to the
  end of lunch, and duplicates are dropped.
* :meth:`Scheduler.next_reminder` always looks forward from *now*, so launching
  the app mid-day (or at 09:15) yields the correct next reminder.

The clock is injectable, so tests never depend on the real time.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import date, datetime, time, timedelta

from .config import Config

Clock = Callable[[], datetime]


def _combine(day: date, moment: time) -> datetime:
    """Combine a date and a (naive, local) time into a datetime."""
    return datetime.combine(day, moment)


class Scheduler:
    """Compute reminder moments from a :class:`~break_timer.config.Config`."""

    #: How many days ahead :meth:`next_reminder` searches before giving up.
    LOOKAHEAD_DAYS = 15

    def __init__(self, config: Config, clock: Clock | None = None) -> None:
        self._config = config
        self._clock: Clock = clock or datetime.now

    # -- basics ----------------------------------------------------------- #
    @property
    def config(self) -> Config:
        """The configuration in use."""
        return self._config

    def now(self) -> datetime:
        """Current local time from the injectable clock."""
        return self._clock()

    def is_workday(self, day: date) -> bool:
        """True when the given date is a configured workday."""
        return day.weekday() in self._config.workdays

    def is_lunch(self, moment: datetime) -> bool:
        """True when ``moment`` falls inside the configured lunch window."""
        config = self._config
        if not config.has_lunch or config.lunch_start is None or config.lunch_end is None:
            return False
        return config.lunch_start <= moment.time() < config.lunch_end

    def in_active_window(self, moment: datetime) -> bool:
        """True when ``moment`` is a workday between START_TIME and END_TIME."""
        return (
            self.is_workday(moment.date())
            and self._config.start_time <= moment.time() < self._config.end_time
        )

    def end_of_day(self, day: date) -> datetime:
        """The END_TIME datetime for ``day``."""
        return _combine(day, self._config.end_time)

    # -- schedule computation --------------------------------------------- #
    def _shift_out_of_lunch(self, moment: datetime) -> datetime | None:
        """Return the alert time for a raw reminder, or ``None`` if it is dropped."""
        if not self.is_lunch(moment):
            return moment
        config = self._config
        if config.lunch_end is None:  # pragma: no cover - guarded by has_lunch
            return None
        return _combine(moment.date(), config.lunch_end)

    def reminders_for_day(self, day: date) -> list[datetime]:
        """All reminder datetimes for a single day (possibly empty)."""
        config = self._config
        if not self.is_workday(day):
            return []

        start = _combine(day, config.start_time)
        end = _combine(day, config.end_time)
        step = timedelta(minutes=config.interval_min)

        reminders: list[datetime] = []
        moment = start + step
        while moment < end:  # never fire at END_TIME
            shifted = self._shift_out_of_lunch(moment)
            if shifted is not None and shifted < end and shifted not in reminders:
                reminders.append(shifted)
            moment += step
        return reminders

    def next_reminder(self, now: datetime | None = None) -> datetime | None:
        """The first reminder strictly after ``now`` (or ``None`` if none exist)."""
        reference = now if now is not None else self.now()
        for offset in range(self.LOOKAHEAD_DAYS + 1):
            day = reference.date() + timedelta(days=offset)
            for moment in self.reminders_for_day(day):
                if moment > reference:
                    return moment
        return None

    def previous_reminder(self, now: datetime | None = None) -> datetime | None:
        """The most recent reminder at or before ``now`` (handy for summaries)."""
        reference = now if now is not None else self.now()
        for offset in range(self.LOOKAHEAD_DAYS + 1):
            day = reference.date() - timedelta(days=offset)
            for moment in reversed(self.reminders_for_day(day)):
                if moment <= reference:
                    return moment
        return None
