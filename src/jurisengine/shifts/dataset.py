"""Load Dataset D and the request, and check both (DESIGN 5.21 item 1; TYP-2, validate at the
boundary). Every problem in a file is collected and refused at once as INVALID_INPUT:<field>.

Rows are append-only: a row named in another row's `supersedes` is dropped, and the newer row is
the one used. Instants are kept in UTC; a timestamp without an explicit offset is rejected.
Only shift.csv, attribute.csv and location.csv are read: Dataset D holds no personal data."""
import csv
import itertools
import json
import re
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from ..period.inputs import WEEKDAYS
from ..period.refusal import Refusal

KEY = re.compile(r"emp-[0-9a-f]{8}")
ATTRIBUTES = ("role", "location_id", "employer_id", "federal_work", "hired_in", "work_week_start",
              "work_week_start_time", "day_start_time", "averaging", "banked_time_agreement", "collective_agreement",
              "farm_or_ranch", "modified_work_schedule", "exemption_review")
BOOLEAN = ("federal_work", "banked_time_agreement", "collective_agreement", "farm_or_ranch", "modified_work_schedule")
JSON_OBJECT = ("averaging", "exemption_review")
CLOCK = ("work_week_start_time", "day_start_time")
LONGEST_SHIFT = timedelta(hours=24)  # DESIGN 5.21: a longer shift is rejected (one statutory day at most)
COLUMNS = {"shift.csv": ("row_id", "employee_key", "start", "end", "supersedes"),
           "attribute.csv": ("row_id", "employee_key", "attribute", "value", "valid_from", "valid_to", "supersedes"),
           "location.csv": ("location_id", "jurisdiction", "timezone")}
REQUEST = ("employee_key", "range", "general_holidays", "claimed_overtime_hours", "policy")


@dataclass(frozen=True)
class Shift:
    row_id: str
    employee_key: str
    start: datetime  # UTC
    end: datetime    # UTC


@dataclass(frozen=True)
class Attribute:
    row_id: str
    employee_key: str
    name: str
    value: object  # str, bool, time or dict, by attribute
    valid_from: date
    valid_to: date | None  # [valid_from, valid_to); None is open

    def covers(self, day: date) -> bool:
        return self.valid_from <= day and (self.valid_to is None or day < self.valid_to)


@dataclass(frozen=True)
class Location:
    location_id: str
    jurisdiction: str
    zone: ZoneInfo


@dataclass(frozen=True)
class Dataset:
    shifts: tuple[Shift, ...]
    attributes: tuple[Attribute, ...]
    locations: dict[str, Location]

    def knows(self, key: str) -> bool:
        return any(r.employee_key == key for r in (*self.shifts, *self.attributes))


@dataclass(frozen=True)
class Request:
    employee_key: str
    start: date
    end: date
    general_holidays: list[str] | None
    claimed_overtime_hours: float | None
    policy: dict | None


def load(folder: Path) -> Dataset:
    problems: list[dict] = []
    tables = {name: _read(Path(folder), name, problems) for name in COLUMNS}
    locations = _locations(tables["location.csv"], problems)
    shifts = _shifts(_current(tables["shift.csv"], "shift", problems), problems)
    attributes = _attributes(_current(tables["attribute.csv"], "attribute", problems), locations, problems)
    _no_overlap(attributes, problems)
    _no_shift_overlap(shifts, problems)
    if problems:
        raise Refusal(f"INVALID_INPUT:{problems[0]['field']}", {"problems": problems})
    return Dataset(tuple(shifts), tuple(attributes), locations)


def request(raw, dataset: Dataset) -> Request:
    """The request (DESIGN 5.21, The request): holidays, claim and policy stay request parameters."""
    if not isinstance(raw, dict) or set(raw) - set(REQUEST):
        raise _invalid("request", f"an object with only {', '.join(REQUEST)}")
    key = raw.get("employee_key")
    if not isinstance(key, str) or not KEY.fullmatch(key) or not dataset.knows(key):
        raise _invalid("employee_key", "not an employee key in Dataset D")
    span = raw.get("range")
    if not isinstance(span, dict):
        raise _invalid("range", "an object with from and to")
    start, end = _date(span.get("from"), "range"), _date(span.get("to"), "range")
    if start > end:
        raise _invalid("range", "from is after to")
    claimed = raw.get("claimed_overtime_hours")
    if claimed is not None and (isinstance(claimed, bool) or not isinstance(claimed, (int, float)) or claimed < 0):
        raise _invalid("claimed_overtime_hours", "a number of hours, 0 or more")
    return Request(key, start, end, raw.get("general_holidays"), claimed, raw.get("policy"))


def _invalid(field: str, reason: str) -> Refusal:
    return Refusal(f"INVALID_INPUT:{field}", {"reason": reason})


def _problem(problems: list[dict], field: str, reason: str) -> None:
    problems.append({"field": field, "reason": reason})


def _read(folder: Path, name: str, problems: list[dict]) -> list[dict]:
    try:
        with (folder / name).open(encoding="utf-8", newline="") as f:
            reader = csv.DictReader(f)
            if tuple(reader.fieldnames or ()) != COLUMNS[name]:
                _problem(problems, name.removesuffix(".csv"), f"{name} columns must be {', '.join(COLUMNS[name])}")
                return []
            return list(reader)
    except OSError as error:
        _problem(problems, name.removesuffix(".csv"), f"{name}: {error.strerror or error}")
        return []


def _current(rows: list[dict], kind: str, problems: list[dict]) -> list[dict]:
    """Rows that no other row supersedes; a `supersedes` naming no row is a problem."""
    ids = {r["row_id"] for r in rows}
    replaced = {r["supersedes"] for r in rows if r["supersedes"]}
    for row in rows:
        if row["supersedes"] and row["supersedes"] not in ids:
            _problem(problems, f"{kind}.supersedes", _cell(f"{kind}.csv", row, "supersedes", "names no row"))
    return [r for r in rows if r["row_id"] not in replaced]


def _cell(file: str, row: dict, column: str, reason: str) -> str:
    """A problem named by file, row ID and column, never by the cell's value (DESIGN 5.21, After
    verifier pass 1: no raw values in messages)."""
    ident = row.get("row_id") or row.get("location_id") or "?"
    return f"{file} row {ident}, column {column}: {reason}"


def _locations(rows: list[dict], problems: list[dict]) -> dict[str, Location]:
    out = {}
    for row in rows:
        try:
            out[row["location_id"]] = Location(row["location_id"], row["jurisdiction"], ZoneInfo(row["timezone"]))
        except (ZoneInfoNotFoundError, ValueError):
            _problem(problems, "location.timezone", _cell("location.csv", row, "timezone", "not an IANA time zone"))
    return out


def _shifts(rows: list[dict], problems: list[dict]) -> list[Shift]:
    out = []
    for row in rows:
        found = len(problems)
        if not KEY.fullmatch(row["employee_key"]):
            _problem(problems, "shift.employee_key", _cell("shift.csv", row, "employee_key", "not emp- and 8 hex digits"))
        start = _instant(row, "start", problems)
        end = _instant(row, "end", problems)
        if start and end and not start < end <= start + LONGEST_SHIFT:
            _problem(problems, "shift.end", _cell("shift.csv", row, "end", "must end after start, within 24 hours"))
        if len(problems) == found:
            out.append(Shift(row["row_id"], row["employee_key"], start, end))
    return out


def _instant(row: dict, column: str, problems: list[dict]) -> datetime | None:
    try:
        value = datetime.fromisoformat(row[column])
    except ValueError:
        _problem(problems, f"shift.{column}", _cell("shift.csv", row, column, "not an ISO 8601 timestamp"))
        return None
    if value.utcoffset() is None:
        _problem(problems, f"shift.{column}", _cell("shift.csv", row, column, "no UTC offset"))
        return None
    return value.astimezone(UTC)


class _Bad(ValueError):
    """A cell that fails its check: the column and the reason, never the value."""

    def __init__(self, column: str, reason: str):
        super().__init__(reason)
        self.column, self.reason = column, reason


def _attributes(rows: list[dict], locations: dict, problems: list[dict]) -> list[Attribute]:
    out = []
    for row in rows:
        name = row["attribute"]
        if name not in ATTRIBUTES:
            _problem(problems, "attribute.attribute", _cell("attribute.csv", row, "attribute", "unknown attribute"))
            continue
        if not KEY.fullmatch(row["employee_key"]):
            _problem(problems, "attribute.employee_key",
                     _cell("attribute.csv", row, "employee_key", "not emp- and 8 hex digits"))
            continue
        try:
            value = _value(name, row["value"], locations)
            start, end = _day(row, "valid_from"), (_day(row, "valid_to") if row["valid_to"] else None)
            if end is not None and end <= start:
                raise _Bad("valid_to", "not after valid_from")
        except _Bad as bad:
            _problem(problems, f"attribute.{name}", _cell("attribute.csv", row, bad.column, bad.reason))
            continue
        out.append(Attribute(row["row_id"], row["employee_key"], name, value, start, end))
    return out


def _value(name: str, text: str, locations: dict):
    if name in BOOLEAN:
        if text not in ("true", "false"):
            raise _Bad("value", "not true or false")
        return text == "true"
    if name in JSON_OBJECT:
        try:
            value = json.loads(text)
        except ValueError:
            value = None
        if not isinstance(value, dict):
            raise _Bad("value", "not a JSON object")
        if name == "averaging" and not _averaging(value):
            raise _Bad("value", "not an averaging object (whole weeks, an ISO first_period_starts)")
        return value
    if name in CLOCK:
        try:
            return time.fromisoformat(text)
        except ValueError:
            raise _Bad("value", "not a time, HH:MM") from None
    if name == "work_week_start" and text not in WEEKDAYS:
        raise _Bad("value", "not a weekday")
    if name == "location_id" and text not in locations:
        raise _Bad("value", "no such location in location.csv")
    return text


def _averaging(value: dict) -> bool:
    weeks, first = value.get("weeks"), value.get("first_period_starts")
    if not isinstance(weeks, int) or isinstance(weeks, bool) or weeks < 1 or not isinstance(first, str):
        return False
    try:
        date.fromisoformat(first)
    except ValueError:
        return False
    return True


def _day(row: dict, column: str) -> date:
    try:
        return date.fromisoformat(row[column])
    except ValueError:
        raise _Bad(column, "not an ISO date") from None


def _no_overlap(attributes: list[Attribute], problems: list[dict]) -> None:
    """For one employee and one attribute, current rows may not overlap."""
    groups: dict[tuple[str, str], list[Attribute]] = {}
    for row in attributes:
        groups.setdefault((row.employee_key, row.name), []).append(row)
    for (_, name), rows in groups.items():
        rows.sort(key=lambda r: r.valid_from)
        for before, after in itertools.pairwise(rows):
            if before.valid_to is None or after.valid_from < before.valid_to:
                _problem(problems, f"attribute.{name}", f"attribute.csv rows {before.row_id} and {after.row_id}, "
                                                          "columns valid_from and valid_to: overlap")


def _no_shift_overlap(shifts: list[Shift], problems: list[dict]) -> None:
    """One employee's current shifts may not overlap (DESIGN 5.21, After verifier pass 2)."""
    for key in sorted({s.employee_key for s in shifts}):
        own = sorted((s for s in shifts if s.employee_key == key), key=lambda s: s.start)
        for before, after in itertools.pairwise(own):
            if after.start < before.end:
                _problem(problems, "shift.start", f"shift.csv rows {before.row_id} and {after.row_id}, "
                                                  "columns start and end: overlap")


def _date(value, field: str) -> date:
    try:
        return date.fromisoformat(value)
    except (TypeError, ValueError) as error:
        raise _invalid(field, "not an ISO date") from error
