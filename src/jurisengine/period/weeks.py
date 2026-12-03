"""Split a range into the statute's periods (DESIGN 5.20 Rule 1; Rule 3 for averaging periods)."""
from dataclasses import dataclass
from datetime import date, timedelta

from ..shifts.messages import missing
from .inputs import WEEKDAYS, Record
from .refusal import Refusal

# The statute fixes the week: (first day, definition section, the definition's opening words)
STATUTE_WEEK = {
    "CA-BC": ("sunday", "bc-esa-1996:s1(1)", '"week" means'),
    "CA": ("sunday", "ca-clc-1985:s166", "week means"),
}
# The employer sets the week: (definition section, the definition's opening words)
EMPLOYER_WEEK = {
    "CA-ON": ("on-esa-2000:s1(1)", "“work week” means"),
    "CA-AB": ("ab-esc-2000:s1(1)", "“work week” means"),
}
WEEK = 7


@dataclass(frozen=True)
class WeekStart:
    weekday: str
    section_id: str  # the definition that fixes or lets the employer set the week
    term: str
    flag: str | None  # WEEK_START_FIXED_BY_STATUTE when the record's value is not used


@dataclass(frozen=True)
class Period:
    start: date
    end: date
    whole: bool  # inside the range at both ends

    def dates(self) -> list[date]:
        return [self.start + timedelta(i) for i in range((self.end - self.start).days + 1)]


def week_start(record: Record, jurisdiction: str) -> WeekStart:
    if jurisdiction in STATUTE_WEEK:
        weekday, section_id, term = STATUTE_WEEK[jurisdiction]
        given = record.work_week_start
        flag = "WEEK_START_FIXED_BY_STATUTE" if given is not None and given != weekday else None
        return WeekStart(weekday, section_id, term, flag)
    section_id, term = EMPLOYER_WEEK[jurisdiction]
    if record.work_week_start is None:
        raise missing("work_week_start", jurisdiction, reason="the employer sets the week; it is never assumed")
    return WeekStart(record.work_week_start, section_id, term, None)


def split(first: date, last: date, anchor: date, days: int) -> list[Period]:
    """Every period of `days` days, aligned on `anchor`, that overlaps [first, last]."""
    start = anchor + timedelta(days * ((first - anchor).days // days))
    periods = []
    while start <= last:
        end = start + timedelta(days - 1)
        periods.append(Period(start, end, first <= start and end <= last))
        start = end + timedelta(1)
    return periods


def weeks(record: Record, weekday: str) -> list[Period]:
    return split(record.range_from, record.range_to, _on_or_before(record.range_from, weekday), WEEK)


def averaging_periods(record: Record, weekday: str) -> list[tuple[Period, str]]:
    """(period, kind): standard weeks before first_period_starts, averaging periods from it."""
    anchor = record.averaging.first_period_starts
    if WEEKDAYS[anchor.weekday()] != weekday:
        raise Refusal("INVALID_INPUT:averaging", {"reason": "first_period_starts must be a week start",
                                                  "week_start": weekday})
    before = [(p, "week") for p in weeks(record, weekday) if p.start < anchor]
    if record.range_to < anchor:
        return before
    after = split(max(record.range_from, anchor), record.range_to, anchor, WEEK * record.averaging.weeks)
    return before + [(p, "averaging_period") for p in after]


def check_weekly_totals(record: Record, weekday: str) -> None:
    for key in record.weekly_totals or {}:
        if WEEKDAYS[key.weekday()] != weekday:
            raise Refusal("INVALID_INPUT:weekly_totals", {"reason": "a key that is not a week start",
                                                          "week_start": weekday})


def _on_or_before(day: date, weekday: str) -> date:
    return day - timedelta((day.weekday() - WEEKDAYS.index(weekday)) % WEEK)
