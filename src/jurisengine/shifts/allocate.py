"""Split shifts into statutory days, once for the whole range (DESIGN 5.21 item 2; After verifier
pass 2). Each day uses the clock in effect on that day. Time is cut into slots: one per statutory
day, and a window wherever two adjacent days' boundaries disagree (a day-start, week-start or time
zone change) or a Canada s. 166 day crosses the s. 166 week. Hours in a window make both adjacent
weeks gaps, as do a BC shift inside another shift's s. 1 day and a day holding more hours than its
length. A parameter a day needs and lacks is a refusal for the segment holding that day."""
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta

from ..period.inputs import DAY_HOURS
from ..period.refusal import Refusal
from . import messages, statday
from .dataset import Shift
from .statday import MIDNIGHT

STRADDLE = "a CLC s. 166 day crosses the s. 166 week boundary"


@dataclass(frozen=True)
class Clock:
    """One day's boundary parameters, from the attributes in effect on that day."""
    place: str | None  # a jurisdiction with a day rule (statday.DAYS), or None
    zone: object       # ZoneInfo; UTC when the day has no location
    day_start: time    # the jurisdiction's own day start (midnight unless the Act leaves it open)
    week_weekday: str | None
    week_time: time | None  # Ontario's work_week_start_time
    missing: str | None = None  # a parameter the day needs and lacks (day_start_time)
    rows: tuple[str, ...] = ()  # the attribute rows that set this clock (location, day start, week start)


@dataclass(frozen=True)
class Slot:
    start: datetime
    end: datetime
    day: date | None  # the statutory day, or None for a window
    window: dict | None = None  # {"after": the day before the window, "reason": ...}


@dataclass
class Allocation:
    hours: dict[date, float]
    rows: dict[date, list[str]]
    lengths: dict[date, float]
    gaps: list[dict] = field(default_factory=list)
    windows: list[dict] = field(default_factory=list)  # {"after", "reason", "hours", "rows"}: hours in no day
    refusals: dict[date, Refusal] = field(default_factory=dict)
    notes: dict[date, str] = field(default_factory=dict)
    # every piece: {"home": statutory day or None, "after": the day before a window or None, "start",
    # "end", "zone", "row"}; the account and the outside-the-range notes read them
    pieces: list[dict] = field(default_factory=list)
    day_b: dict[date, list[str]] = field(default_factory=dict)  # BC: shifts placed by s. 1(1) day (b)


def allocate(shifts: list[Shift], clocks: dict[date, Clock]) -> Allocation:
    """`clocks` covers the range with a margin of days on each side."""
    dates = sorted(clocks)
    out = Allocation({d: 0.0 for d in dates}, {d: [] for d in dates},
                     {d: statday.length(d, clocks[d].day_start, clocks[d].zone) for d in dates})
    slots = _slots(clocks)
    for shift in sorted(shifts, key=lambda s: s.start):
        _place(shift, slots, clocks, out)
        _week_time_needed(shift, clocks, out)
    out.gaps += _window_gaps(out, clocks)
    out.gaps += _inside_bc_day(shifts, slots, clocks)
    out.gaps += _over_length(out, clocks)
    out.gaps += _shared_bc_day(out, clocks)
    out.notes = {d: f"{d.isoformat()}: clock change; the day had {h:g} hours"
                 for d, h in out.lengths.items() if h != DAY_HOURS}
    for day, clock in clocks.items():
        if clock.missing:
            out.refusals.setdefault(day, messages.missing(clock.missing, clock.place))
    return out


def _bounds(day: date, clock: Clock) -> tuple[datetime, datetime]:
    """The day's start and end under its own clock (Ontario's week start time moves them)."""
    start = statday.at(day, clock.day_start, clock.zone)
    end = statday.at(day + timedelta(1), clock.day_start, clock.zone)
    if clock.place == "CA-ON" and clock.week_time:
        if statday.is_week_start(day, clock.week_weekday):
            start = statday.at(day, clock.week_time, clock.zone)
        if statday.is_week_start(day + timedelta(1), clock.week_weekday):
            end = statday.at(day + timedelta(1), clock.week_time, clock.zone)
    return start, end


def _slots(clocks: dict[date, Clock]) -> list[Slot]:
    dates = sorted(clocks)
    bounds = {d: _bounds(d, clocks[d]) for d in dates}
    slots = []
    for i, day in enumerate(dates):
        start = bounds[day][0] if i == 0 else max(bounds[day][0], bounds[dates[i - 1]][1])
        end = bounds[day][1] if i == len(dates) - 1 else min(bounds[day][1], bounds[dates[i + 1]][0])
        slots += _day_slots(day, start, end, clocks[day])
        if i < len(dates) - 1:
            slots += _window(day, bounds[day][1], dates[i + 1], bounds[dates[i + 1]][0], clocks)
    return slots


def _day_slots(day: date, start: datetime, end: datetime, clock: Clock) -> list[Slot]:
    """The day; for Canada, its part past midnight Saturday is a window (an s. 166 day across the week)."""
    if clock.place == "CA" and statday.is_week_start(day + timedelta(1), clock.week_weekday):
        midnight = statday.at(day + timedelta(1), MIDNIGHT, clock.zone)
        if start < midnight < end:
            return [Slot(start, midnight, day), Slot(midnight, end, None, {"after": day, "reason": STRADDLE})]
    return [Slot(start, end, day)]


def _window(day: date, old: datetime, after: date, new: datetime, clocks: dict[date, Clock]) -> list[Slot]:
    """Between one day's end under its clock and the next day's start under the next clock."""
    if old == new:
        return []
    before, later = set(clocks[day].rows), set(clocks[after].rows)
    reason = f"hours between the {_rows(before - later)} and {_rows(later - before)} boundaries"
    return [Slot(min(old, new), max(old, new), None, {"after": day, "reason": reason})]


def _rows(ids: set[str]) -> str:
    """Attribute rows, never their values (DESIGN 5.21, After verifier pass 3)."""
    shown = sorted(ids)
    return f"row {shown[0]}" if len(shown) == 1 else f"rows {', '.join(shown)}" if shown else "same rows"


def _place(shift: Shift, slots: list[Slot], clocks: dict[date, Clock], out: Allocation) -> None:
    pieces = [(slot, _hours(max(slot.start, shift.start), min(slot.end, shift.end)))
              for slot in slots if slot.start < shift.end and shift.start < slot.end]
    first = pieces[0][0].day if pieces else None
    if first is not None and clocks[first].place == "CA-BC" and len(pieces) > 1:
        whole = Slot(shift.start, shift.end, first)  # s. 1(1) "day" (b): the day the shift starts
        pieces = [(whole, sum(h for _, h in pieces))]
        out.day_b.setdefault(first, []).append(shift.row_id)
    for slot, hours in pieces:
        zone = clocks[slot.day or slot.window["after"]].zone
        out.pieces.append({"home": slot.day, "after": None if slot.day else slot.window["after"],
                           "start": max(slot.start, shift.start), "end": min(slot.end, shift.end),
                           "zone": zone, "row": shift.row_id})
        if slot.day is None:
            _add_window(out, slot.window, hours, shift.row_id)
            continue
        out.hours[slot.day] += hours
        if shift.row_id not in out.rows[slot.day]:
            out.rows[slot.day].append(shift.row_id)


def _add_window(out: Allocation, window: dict, hours: float, row_id: str) -> None:
    for known in out.windows:
        if (known["after"], known["reason"]) == (window["after"], window["reason"]):
            known["hours"] += hours
            known["rows"] += [] if row_id in known["rows"] else [row_id]
            return
    out.windows.append({**window, "hours": hours, "rows": [row_id]})


def _week_time_needed(shift: Shift, clocks: dict[date, Clock], out: Allocation) -> None:
    """Ontario: a shift across the start of the work week needs the hour the week begins."""
    for day, clock in clocks.items():
        if clock.place != "CA-ON" or clock.week_time or not statday.is_week_start(day, clock.week_weekday):
            continue
        if shift.start < statday.at(day, MIDNIGHT, clock.zone) < shift.end:
            shown = f"{_minutes(shift.start, clock)}..{_minutes(shift.end, clock)}"
            refusal = messages.missing("work_week_start_time", "CA-ON", span=shown)
            for each in (day - timedelta(1), day):
                out.refusals.setdefault(each, refusal)


def _window_gaps(out: Allocation, clocks: dict[date, Clock]) -> list[dict]:
    gaps = []
    for window in out.windows:
        if window["hours"] > 0:
            day = window["after"]
            kind = "day_week_boundary" if window["reason"] == STRADDLE else "boundary_window"
            gaps.append(_both_weeks(day, day + timedelta(1), clocks, kind, window["reason"], window["rows"]))
    return gaps


def _both_weeks(first: date, last: date, clocks: dict[date, Clock], kind: str, reason: str, rows: list) -> dict:
    start = statday.week_of(first, _weekday(clocks, first))
    end = statday.week_of(last, _weekday(clocks, last)) + timedelta(6)
    return {"start": start.isoformat(), "end": end.isoformat(), "kind": kind, "reason": reason, "rows": list(rows)}


def _weekday(clocks: dict[date, Clock], day: date) -> str:
    clock = clocks.get(day)
    return (clock.week_weekday if clock else None) or "sunday"


def _inside_bc_day(shifts: list[Shift], slots: list[Slot], clocks: dict[date, Clock]) -> list[dict]:
    gaps = []
    for outer in shifts:
        day = next((s.day for s in slots if s.start <= outer.start < s.end), None)
        if day is None or clocks[day].place != "CA-BC":
            continue
        zone = clocks[day].zone
        if statday.at(day + timedelta(1), MIDNIGHT, zone) >= outer.end:
            continue  # not a shift that continues over midnight
        ends = outer.start + timedelta(hours=DAY_HOURS)
        for inner in shifts:
            if inner is not outer and outer.start <= inner.start < ends:
                reason = f"shift {inner.row_id} inside the s. 1 day of shift {outer.row_id}"
                later = statday.local_date(inner.start, zone)
                gaps.append(_both_weeks(day, later, clocks, "shift_day", reason, [outer.row_id, inner.row_id]))
    return gaps


def _over_length(out: Allocation, clocks: dict[date, Clock]) -> list[dict]:
    """A statutory day holding more hours than its elapsed length (BC day (a) and (b) stacked, or
    Ontario hours before work_week_start_time piled on one date) is a gap naming its rows."""
    return [_both_weeks(d, d, clocks, "day_over_length", "the statutory day holds more hours than its length",
                        out.rows[d])
            for d, hours in out.hours.items() if hours > out.lengths[d] + 1e-9]


def _shared_bc_day(out: Allocation, clocks: dict[date, Clock]) -> list[dict]:
    """BC: a date holding a day (a) shift and a day (b) shift. The Act does not say whether they share
    one statutory day, so the week is a gap."""
    return [_both_weeks(d, d, clocks, "shared_day", (f"day (a) and day (b) shifts on {d.isoformat()}; the Act "
                                                     "does not say whether they share a day"), out.rows[d])
            for d, b_rows in out.day_b.items() if d in out.rows and len(out.rows[d]) > len(b_rows)]


def _hours(start: datetime, end: datetime) -> float:
    return (end - start).total_seconds() / 3600


def _minutes(instant: datetime, clock: Clock) -> str:
    return instant.astimezone(clock.zone).isoformat(timespec="minutes")
