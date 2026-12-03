"""Parse and check the period record (DESIGN 5.20, Input). A malformed field refuses
INVALID_INPUT:<field>; a field the jurisdiction's rule needs refuses MISSING_PARAMETER:<field> (DESIGN 5.21 item 3)."""
import json
from dataclasses import dataclass
from datetime import date

from ..service.facts import Employment, Facts, Presence, Residence
from ..shifts.messages import missing
from .refusal import Refusal

FIELDS = ("worker", "facts", "range", "work_week_start", "daily_hours", "weekly_totals", "general_holidays",
          "averaging", "banked_time_agreement", "role", "exemption_review", "claimed_overtime_hours", "policy",
          "modified_work_schedule", "farm_or_ranch", "collective_agreement")
WEEKDAYS = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")
DAY_HOURS = 24  # a calendar day's hours, the most a record can attribute to one date
# DESIGN 5.20 Rule 2: the jurisdictions whose overtime rule counts the day, with the clause that does
DAILY_RULE = {"CA-BC": "BC ESA, s. 40(1)", "CA": "CLC, s. 169(1)(a)", "CA-AB": "AB ESC, s. 21(a)"}
# DESIGN 5.20, Holidays: a holiday week can be a gap in all four, so the record must list the holidays
HOLIDAY_RULE = {"CA-ON": "ESA 2000, s. 31", "CA-BC": "BC ESA, s. 46", "CA": "CLC, s. 169(3)",
                "CA-AB": "AB ESC, s. 33"}


class _Object(dict):
    """A JSON object that remembers keys given more than once (the last value is kept)."""
    duplicates: tuple[str, ...] = ()


def _object(pairs: list[tuple[str, object]]) -> _Object:
    out = _Object(pairs)
    seen: set[str] = set()
    out.duplicates = tuple(k for k, _ in pairs if k in seen or seen.add(k))
    return out


def loads(text: str) -> dict:
    """JSON text to a record; an object with a key given twice is refused when that field is parsed."""
    return json.loads(text, object_pairs_hook=_object)


@dataclass(frozen=True)
class Averaging:
    weeks: int
    first_period_starts: date


@dataclass(frozen=True)
class Policy:
    pre_approval_required: bool | None
    pays_overtime_hours: float | None


@dataclass(frozen=True)
class Record:
    name: str
    person_id: str | None
    employer_id: str | None
    facts: Facts | None
    range_from: date
    range_to: date
    work_week_start: str | None
    daily_hours: dict[date, float] | None
    weekly_totals: dict[date, float] | None
    general_holidays: tuple[date, ...] | None
    averaging: Averaging | None
    banked_time_agreement: bool
    role: str | None
    exemption_review: dict | None
    claimed_overtime_hours: float | None
    policy: Policy | None
    modified_work_schedule: bool | None
    farm_or_ranch: bool | None
    collective_agreement: bool | None


def parse(raw, day_lengths: dict[date, float] | None = None) -> Record:
    """`day_lengths`: each statutory day's elapsed hours when the hours come from shifts (DESIGN
    5.21, Found in the build: 25 or 23 on a clock-change day); a hand-entered record keeps 0 to 24."""
    if not isinstance(raw, dict):
        raise Refusal("INVALID_INPUT:record", {"reason": "the record must be a JSON object"})
    if getattr(raw, "duplicates", ()):
        raise Refusal(f"INVALID_INPUT:{raw.duplicates[0]}", {"reason": "field given twice"})
    unknown = sorted(set(raw) - set(FIELDS))
    if unknown:
        raise Refusal(f"INVALID_INPUT:{unknown[0]}", {"reason": "unknown field", "fields": unknown})
    worker = _worker(raw.get("worker"), raw.get("facts"))
    start, end = _range(raw.get("range"))
    daily, weekly = _hours(raw.get("daily_hours"), raw.get("weekly_totals"), day_lengths or {})
    _inside(daily, "daily_hours", start, end)
    _inside(weekly, "weekly_totals", start, end)
    return Record(
        name=worker.get("name") or "", person_id=worker.get("person_id"), employer_id=worker.get("employer_id"),
        facts=_facts(raw.get("facts")), range_from=start, range_to=end,
        work_week_start=_weekday(raw.get("work_week_start")), daily_hours=daily, weekly_totals=weekly,
        general_holidays=_holidays(raw.get("general_holidays")), averaging=_averaging(raw.get("averaging")),
        banked_time_agreement=_flag(raw.get("banked_time_agreement"), "banked_time_agreement") or False,
        role=_text(raw.get("role"), "role"), exemption_review=_review(raw.get("exemption_review")),
        claimed_overtime_hours=_hours_figure(raw.get("claimed_overtime_hours"), "claimed_overtime_hours"),
        policy=_policy(raw.get("policy")),
        modified_work_schedule=_flag(raw.get("modified_work_schedule"), "modified_work_schedule"),
        farm_or_ranch=_flag(raw.get("farm_or_ranch"), "farm_or_ranch"),
        collective_agreement=_flag(raw.get("collective_agreement"), "collective_agreement"))


def require_for(record: Record, jurisdiction: str) -> None:
    """DESIGN 5.20 Rule 2 and the holiday rules: inputs the jurisdiction's rule needs."""
    if record.daily_hours is None and record.weekly_totals is None:
        raise missing("daily_hours", jurisdiction, reason="the record has no hours")
    if jurisdiction in DAILY_RULE and record.daily_hours is None:
        raise missing("daily_hours", jurisdiction, reason="the rule counts the day; weekly totals are not enough")
    if jurisdiction in HOLIDAY_RULE and record.general_holidays is None:
        raise missing("general_holidays", jurisdiction)
    if jurisdiction == "CA" and record.modified_work_schedule is None:
        raise missing("modified_work_schedule", jurisdiction, reason="standard hours may come from a s. 170 schedule")


def _invalid(field: str, reason: str) -> Refusal:
    return Refusal(f"INVALID_INPUT:{field}", {"reason": reason})


def _date(value, field: str) -> date:
    if not isinstance(value, str):
        raise _invalid(field, "dates are ISO strings, YYYY-MM-DD")
    try:
        return date.fromisoformat(value)
    except ValueError as error:
        raise _invalid(field, "not an ISO date") from error  # no raw value (DESIGN 5.21)


def _optional_date(value, field: str) -> date | None:
    return None if value is None else _date(value, field)


def _number(value) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _text(value, field: str) -> str | None:
    if value is not None and not isinstance(value, str):
        raise _invalid(field, "must be a string or null")
    return value or None


def _flag(value, field: str) -> bool | None:
    if value is not None and not isinstance(value, bool):
        raise _invalid(field, "must be true, false or null")
    return value


def _worker(worker, facts) -> dict:
    if not isinstance(worker, dict):
        raise _invalid("worker", "must be an object with person_id and employer_id")
    for key in ("name", "person_id", "employer_id"):
        _text(worker.get(key), f"worker.{key}")
    if facts is None and not (worker.get("person_id") and worker.get("employer_id")):
        raise _invalid("worker", "needs person_id and employer_id, or an inline facts object")
    return worker


def _range(value) -> tuple[date, date]:
    if not isinstance(value, dict):
        raise _invalid("range", "must be an object with from and to")
    start, end = _date(value.get("from"), "range"), _date(value.get("to"), "range")
    if start > end:
        raise _invalid("range", "from is after to")
    return start, end


def _weekday(value) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str) or value.casefold() not in WEEKDAYS:
        raise _invalid("work_week_start", f"must be one of {', '.join(WEEKDAYS)}")
    return value.casefold()


def _hours_map(value, field: str, most: float, lengths: dict[date, float] | None = None) -> dict[date, float] | None:
    if value is None:
        return None
    if not isinstance(value, dict):
        raise _invalid(field, "must be an object keyed by ISO date")
    if getattr(value, "duplicates", ()):
        raise _invalid(field, "a date given twice")
    out = {}
    for key, hours in value.items():
        day = _date(key, field)
        limit = (lengths or {}).get(day, most)
        if not _number(hours) or not 0 <= hours <= limit:
            raise _invalid(field, f"hours must be a number from 0 to {limit:g} on each date")
        if day in out:
            raise _invalid(field, "a date given twice")
        out[day] = float(hours)
    return out


def _inside(hours: dict[date, float] | None, field: str, start: date, end: date) -> None:
    outside = sorted(day for day in hours or {} if not start <= day <= end)
    if outside:
        raise _invalid(field, "a date outside the range")


def _hours(daily, weekly, lengths: dict[date, float]) -> tuple[dict | None, dict | None]:
    if daily is not None and weekly is not None:
        raise _invalid("weekly_totals", "give daily_hours or weekly_totals, not both")
    return _hours_map(daily, "daily_hours", DAY_HOURS, lengths), _hours_map(weekly, "weekly_totals", 7 * DAY_HOURS)


def _holidays(value) -> tuple[date, ...] | None:
    if value is None:
        return None
    if not isinstance(value, list):
        raise _invalid("general_holidays", "must be a list of ISO dates")
    return tuple(_date(day, "general_holidays") for day in value)


def _averaging(value) -> Averaging | None:
    if value is None:
        return None
    if not isinstance(value, dict):
        raise _invalid("averaging", "must be an object with weeks and first_period_starts")
    weeks = value.get("weeks")
    if not isinstance(weeks, int) or isinstance(weeks, bool) or weeks < 1:
        raise _invalid("averaging", "weeks must be a whole number of weeks")
    return Averaging(weeks, _date(value.get("first_period_starts"), "averaging"))


def _review(value) -> dict | None:
    if value is None:
        return None
    if not isinstance(value, dict):
        raise _invalid("exemption_review", "must be an object with instrument, result and by")
    for key in ("instrument", "result", "by"):
        _text(value.get(key), f"exemption_review.{key}")
    return value


def _hours_figure(value, field: str) -> float | None:
    if value is None:
        return None
    if not _number(value) or value < 0:
        raise _invalid(field, "must be a number of hours, 0 or more")
    return float(value)


def _policy(value) -> Policy | None:
    if value is None:
        return None
    if not isinstance(value, dict):
        raise _invalid("policy", "must be an object")
    return Policy(_flag(value.get("pre_approval_required"), "policy.pre_approval_required"),
                  _hours_figure(value.get("pays_overtime_hours"), "policy.pays_overtime_hours"))


def _facts(value) -> Facts | None:
    if value is None:
        return None
    if not isinstance(value, dict):
        raise _invalid("facts", "must be an object with employments, residences and presences")
    try:
        return Facts(tuple(_employment(e) for e in value.get("employments") or ()),
                     tuple(_dated(Residence, r) for r in value.get("residences") or ()),
                     tuple(_dated(Presence, p) for p in value.get("presences") or ()))
    except (TypeError, AttributeError, KeyError) as error:
        raise _invalid("facts", f"malformed: {error}") from error


def _employment(row: dict) -> Employment:
    federal = _flag(row.get("federal_work"), "facts.federal_work")
    return Employment(row["location_jurisdiction"], federal, row.get("hired_in"),
                      _date(row["effective_from"], "facts"), _optional_date(row.get("effective_to"), "facts"))


def _dated(kind, row: dict):
    return kind(row["jurisdiction"], row["kind"], _date(row["effective_from"], "facts"),
                _optional_date(row.get("effective_to"), "facts"))
