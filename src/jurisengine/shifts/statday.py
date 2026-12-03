"""Each jurisdiction's statutory day and week boundaries (DESIGN 5.21, item 2), read from the corpus:

- Ontario: no "day"; calendar dates, and the work week the employer selects (ESA 2000, s. 1(1)).
- British Columbia: s. 1(1) "day", (a) midnight to midnight, (b) for a shift over midnight, the
  24 hours from its start.
- Canada: CLC s. 166 "day", any 24 consecutive hours, so `day_start_time` is required; the week
  runs midnight Saturday to midnight Saturday.
- Alberta: ESC s. 1(1) "work day", midnight or the employer's consistent practice, so
  `day_start_time` is required; the work week starts at that hour on its start day.

Boundaries are local wall-clock times; hours are elapsed time between UTC instants."""
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta

from ..period.inputs import WEEKDAYS
from ..period.weeks import STATUTE_WEEK

MIDNIGHT = time(0, 0)


@dataclass(frozen=True)
class DayRule:
    section_id: str
    opening: str    # the definition's opening words, for the verbatim quote
    term: str       # the defined term, as messages and day lines name it
    day_parameter: str | None  # the attribute that fixes the hour the day starts, when the Act leaves it open


DAYS = {
    "CA-ON": DayRule("on-esa-2000:s1(1)", "“work week” means", "work week", None),
    "CA-BC": DayRule("bc-esa-1996:s1(1)", '"day" means', "day", None),
    "CA": DayRule("ca-clc-1985:s166", "day means", "day", "day_start_time"),
    "CA-AB": DayRule("ab-esc-2000:s1(1)", "“work day” means", "work day", "day_start_time"),
}


def week_weekday(place: str | None, given: str | None) -> str | None:
    """The first day of the week: fixed by the statute (BC, Canada) or the employer's attribute."""
    if place in STATUTE_WEEK:
        return STATUTE_WEEK[place][0]
    return given


def week_of(day: date, weekday: str) -> date:
    """The first day of the week containing `day`."""
    return day - timedelta((day.weekday() - WEEKDAYS.index(weekday)) % 7)


def is_week_start(day: date, weekday: str | None) -> bool:
    return weekday is not None and WEEKDAYS[day.weekday()] == weekday


def at(day: date, clock: time, zone) -> datetime:
    """The UTC instant of a local wall-clock time."""
    return datetime.combine(day, clock, tzinfo=zone).astimezone(UTC)


def local_date(instant: datetime, zone) -> date:
    return instant.astimezone(zone).date()


def length(day: date, clock: time, zone) -> float:
    """Elapsed hours of the statutory day that starts on `day` at `clock` (23 or 25 at a clock change)."""
    return (at(day + timedelta(1), clock, zone) - at(day, clock, zone)).total_seconds() / 3600
