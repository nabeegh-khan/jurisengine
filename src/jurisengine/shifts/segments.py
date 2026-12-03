"""Cut the range wherever a weekly attribute changes (DESIGN 5.21, versioned attributes per day).

A change on a week boundary starts a new segment. A change inside a week makes that week a gap,
because the weekly arithmetic of 5.20 needs one rule for the whole week (the split-period rule of
5.3 keeps each side whole)."""
import itertools
from dataclasses import dataclass
from datetime import date, timedelta
from zoneinfo import ZoneInfo

from . import statday, versions
from .allocate import Clock
from .dataset import Attribute, Dataset
from .statday import DAYS, MIDNIGHT

NO_ZONE = ZoneInfo("UTC")  # a day with no location: its hours are counted, its segment refuses

# Attributes that decide a week's rule; jurisdiction and time zone come from the employment rows
WEEKLY = ("role", "work_week_start", "work_week_start_time", "day_start_time", "averaging", "banked_time_agreement",
          "collective_agreement", "farm_or_ranch", "modified_work_schedule", "exemption_review")


@dataclass(frozen=True)
class Day:
    day: date
    rows: dict[str, Attribute]
    jurisdiction: str | None
    zone: object

    def key(self) -> tuple:
        return (self.jurisdiction, str(self.zone), *(versions.value(self.rows, n) for n in WEEKLY))

    def weekday(self) -> str | None:
        return statday.week_weekday(self.jurisdiction, versions.value(self.rows, "work_week_start"))


@dataclass(frozen=True)
class Run:
    """Consecutive days whose weekly attributes are the same; `first` stands for all of them."""
    start: date
    end: date
    first: Day


def days(dataset: Dataset, key: str, start: date, end: date) -> list[Day]:
    out = []
    for n in range((end - start).days + 1):
        day = start + timedelta(n)
        rows = versions.in_effect(dataset, key, day)
        out.append(Day(day, rows, versions.jurisdiction(rows, dataset, day), versions.zone(rows, dataset)))
    return out


def clock(day: Day) -> Clock:
    """The day's boundary parameters: each jurisdiction's own day start (DESIGN 5.21 item 2)."""
    place = day.jurisdiction if day.jurisdiction in DAYS else None
    needs = DAYS[place].day_parameter if place else None
    given = versions.value(day.rows, "day_start_time")
    week_time = versions.value(day.rows, "work_week_start_time") if place == "CA-ON" else None
    used = ["location_id", "work_week_start", *(["day_start_time"] if needs else []),
            *(["work_week_start_time"] if place == "CA-ON" else [])]
    rows = tuple(day.rows[n].row_id for n in used if n in day.rows)
    return Clock(place, day.zone or NO_ZONE, (given or MIDNIGHT) if needs else MIDNIGHT,
                 statday.week_weekday(place, versions.value(day.rows, "work_week_start")), week_time,
                 needs if needs and given is None else None, rows)


def runs(found: list[Day]) -> list[Run]:
    out: list[Run] = []
    for day in found:
        if out and out[-1].first.key() == day.key():
            out[-1] = Run(out[-1].start, day.day, out[-1].first)
        else:
            out.append(Run(day.day, day.day, day))
    return out


def changes(found: list[Run], start: date, end: date) -> list[dict]:
    """A gap for each change that falls inside a week, clipped to the range."""
    gaps = []
    for before, after in itertools.pairwise(found):
        weekdays = (before.first.weekday(), after.first.weekday())
        if all(statday.is_week_start(after.start, w) for w in weekdays):
            continue
        first_week = weekdays[0] or weekdays[1] or "sunday"
        last_week = weekdays[1] or first_week
        gap_start = max(start, statday.week_of(after.start - timedelta(1), first_week))
        gap_end = min(end, statday.week_of(after.start, last_week) + timedelta(6))
        gaps.append(_gap(before.first, after.first, gap_start, gap_end))
    return gaps


def cut(start: date, end: date, blocked: set[date]) -> list[tuple[date, date]]:
    """The stretches of [start, end] outside the blocked dates."""
    pieces: list[tuple[date, date]] = []
    for n in range((end - start).days + 1):
        day = start + timedelta(n)
        if day in blocked:
            continue
        if pieces and pieces[-1][1] == day - timedelta(1):
            pieces[-1] = (pieces[-1][0], day)
        else:
            pieces.append((day, day))
    return pieces


def blocked(gaps: list[dict]) -> set[date]:
    out = set()
    for gap in gaps:
        first, last = date.fromisoformat(gap["start"]), date.fromisoformat(gap["end"])
        out |= {first + timedelta(n) for n in range((last - first).days + 1)}
    return out


def _gap(before: Day, after: Day, start: date, end: date) -> dict:
    name = _changed(before, after)
    row = after.rows.get(name) or before.rows.get(name)
    row_id = row.row_id if row else "none"
    return {"start": start.isoformat(), "end": end.isoformat(), "kind": "attribute_change",
            "reason": f"attribute {name} changed on {after.day.isoformat()} (row {row_id}); the week needs one rule",
            "rows": [row_id], "dates": [after.day.isoformat()]}


def _changed(before: Day, after: Day) -> str:
    """The attribute behind the change: an employment row when the jurisdiction or zone changed,
    otherwise the first weekly attribute whose value differs."""
    moved = (before.jurisdiction, str(before.zone)) != (after.jurisdiction, str(after.zone))
    for name in versions.EMPLOYMENT if moved else WEEKLY:
        if versions.value(before.rows, name) != versions.value(after.rows, name):
            return name
    return "location_id"
