"""Synthetic employee records for the demo page (DESIGN 5.10). Hours and role live here,
server-side; the page names a record by id and cannot send either. A record may also carry its
shift entries by place and the clarifying facts its administrator has answered (DESIGN 5.30)."""
import json
import math
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from ..reference import JURISDICTIONS
from ..service.exemptions import RECORD_ROLES
from ..service.scope_rules import CLARIFY

KNOWN = frozenset(j["code"] for j in JURISDICTIONS) - {"CA"}  # places: provinces and territories only (5.30)
FACT_CODES = frozenset(CLARIFY.values())


@dataclass(frozen=True)
class Shift:
    day: int  # 0 is Monday, 6 is Sunday, as in Record.hours
    place: str
    jurisdiction: str
    hours: float


@dataclass(frozen=True)
class Record:
    id: str
    label: str
    person_id: str
    employer_id: str
    role: str | None
    hours: tuple[float, ...]  # Monday to Sunday
    as_of: date
    shifts: tuple[Shift, ...] = ()  # hours by place (5.30); when given, each day's sum is that day's hours
    answered: tuple[tuple[str, bool], ...] = ()  # clarifying facts the record states (5.30 rule 1)


def load_records(path: Path) -> dict[str, Record]:
    records: dict[str, Record] = {}
    for raw in json.loads(Path(path).read_text(encoding="utf-8-sig")):
        role, hours = raw.get("role"), tuple(raw["hours"])
        if role is not None and role not in RECORD_ROLES:
            raise ValueError(f"record {raw['id']}: role must be one of {sorted(RECORD_ROLES)}")
        if len(hours) != 7 or any(h < 0 or h > 24 for h in hours):
            raise ValueError(f"record {raw['id']}: hours must be seven days of 0 to 24")
        if raw["id"] in records:
            raise ValueError(f"record {raw['id']}: duplicate id")
        shifts = _shifts(raw["id"], raw.get("shifts", []), hours)  # validated: list of objects
        answered = _answered(raw["id"], raw.get("answered", {}))
        records[raw["id"]] = Record(raw["id"], raw["label"], raw["person_id"], raw["employer_id"],
                                    role, hours, date.fromisoformat(raw["as_of"]), shifts, answered)
    if not records:
        raise ValueError("the records file holds no records")
    return records


def _shifts(rid: str, raw: list[dict], hours: tuple[float, ...]) -> tuple[Shift, ...]:
    if not isinstance(raw, list) or not all(isinstance(s, dict) for s in raw):
        raise ValueError(f"record {rid}: shifts must be a list of shift entries")
    for s in raw:
        day, h, place = s.get("day"), s.get("hours"), s.get("place")
        if (type(day) is not int or day not in range(7) or type(h) not in (int, float) or not h > 0
                or not isinstance(place, str) or not place.strip() or not isinstance(s.get("jurisdiction"), str)
                or s.get("jurisdiction") not in KNOWN):
            raise ValueError(f"record {rid}: shifts need a day 0 to 6, a place, a province or territory and hours")
    shifts = tuple(Shift(s["day"], s["place"], s["jurisdiction"], s["hours"]) for s in raw)
    if shifts and any(not math.isclose(sum(s.hours for s in shifts if s.day == d), hours[d], abs_tol=1e-9)
                      for d in range(7)):
        raise ValueError(f"record {rid}: the shifts of each day must add up to that day's hours")
    return shifts


def _answered(rid: str, raw: dict) -> tuple[tuple[str, bool], ...]:
    if not isinstance(raw, dict) or any(code not in FACT_CODES or not isinstance(value, bool) for code, value in raw.items()):
        raise ValueError(f"record {rid}: answered maps clarifying fact codes {sorted(FACT_CODES)} to true or false")
    return tuple(sorted(raw.items()))
