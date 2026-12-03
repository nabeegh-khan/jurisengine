"""DESIGN 5.21, After verifier passes 2 and 3, Conservation: for every result, hours in computed
periods plus hours not computed (gaps and refused segments) equal every hour whose statutory day is
in the range; the hours worked on the range's calendar dates equal the shifts' hours clipped to the
range, computed here without the engine; and no computed period holds a gap date.

The generator varies, with a fixed seed: mid-week changes of location (and time zone), day start,
week start, week-start time and role; ranges that start and end mid-week; shifts at the edges."""
import json
import random
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

import pytest
from shift_helpers import DATA, rows

from jurisengine.shifts.dataset import Attribute, Dataset, Location, Shift
from jurisengine.shifts.run import run, run_dataset

WIDE = ("2026-09-27", "2026-11-07")  # every fixture shift is inside, away from both edges
SEED, LAYOUTS = 5213, 150
UTC = ZoneInfo("UTC")
LOCATIONS = {"l-tor": Location("l-tor", "CA-ON", ZoneInfo("America/Toronto")),
             "l-van": Location("l-van", "CA-BC", ZoneInfo("America/Vancouver")),
             "l-cal": Location("l-cal", "CA-AB", ZoneInfo("America/Edmonton"))}


def _elapsed(start: str, end: str) -> float:
    return (datetime.fromisoformat(end) - datetime.fromisoformat(start)).total_seconds() / 3600


def _fixture_total(key: str) -> float:
    shifts = [r for r in rows("shift.csv") if r["employee_key"] == key]
    replaced = {r["supersedes"] for r in shifts if r["supersedes"]}
    return sum(_elapsed(r["start"], r["end"]) for r in shifts if r["row_id"] not in replaced)


def _dates(first: str, last: str) -> set[date]:
    a, b = date.fromisoformat(first), date.fromisoformat(last)
    return {a + timedelta(n) for n in range((b - a).days + 1)}


def _no_period_on_a_gap(result: dict) -> None:
    gap_dates = set().union(*(_dates(g["start"], g["end"]) for g in result["gaps"]))
    for segment in result["segments"]:
        for period in segment["result"]["periods"]:
            assert not _dates(period["start"], period["end"]) & gap_dates, period


def _conserved(result: dict, worked: float) -> None:
    hours = result["hours"]
    assert hours["computed"] + hours["not_computed"] == pytest.approx(hours["in_range"]), hours
    computed = sum(p["hours_worked"] for s in result["segments"] for p in s["result"]["periods"])
    assert hours["computed"] == pytest.approx(computed)
    if not hours["exempt"]:  # an exempt segment shows no hours, so the calendar total cannot be compared
        assert hours["worked_in_range"] == pytest.approx(worked), hours
    _no_period_on_a_gap(result)


@pytest.mark.parametrize("key", sorted({r["employee_key"] for r in rows("attribute.csv")}))
def test_every_fixture_conserves_hours(key, bc_ports):
    raw = {"employee_key": key, "range": {"from": WIDE[0], "to": WIDE[1]}, "general_holidays": [],
           "claimed_overtime_hours": None, "policy": None}
    result = run(DATA, raw, bc_ports)
    _conserved(result, _fixture_total(key))
    if not result["hours"]["exempt"]:
        assert result["hours"]["in_range"] == pytest.approx(_fixture_total(key))  # no shift near the edges


def _review(instrument: str) -> dict:
    return {"instrument": instrument, "result": "not_exempt", "by": "payroll"}


PLACES = {  # name -> the attributes a record in that place needs
    "ca": {"location_id": "l-tor", "federal_work": True, "modified_work_schedule": False,
           "exemption_review": _review("regulations under CLC, ss. 167(2)(b) and 175")},
    "on": {"location_id": "l-tor", "federal_work": False, "exemption_review": _review("O. Reg. 285/01")},
    "ab": {"location_id": "l-cal", "federal_work": False, "farm_or_ranch": False,
           "exemption_review": _review("Alta. Reg. 14/1997")},
    "bc": {"location_id": "l-van", "federal_work": False, "collective_agreement": False,
           "exemption_review": _review("B.C. Reg. 396/95")},
}
CHOICES = {"day_start_time": [time(0), time(6), time(18)], "work_week_start": ["sunday", "monday"],
           "work_week_start_time": [None, time(6)], "role": ["analyst", "analyst", "manager"]}


class _Rows:
    """Attribute rows for one generated employee, each attribute switching value on a change date."""

    def __init__(self, key: str):
        self.key, self.out = key, []

    def add(self, name: str, values: list, change: date) -> None:
        bounds = [(date(2026, 1, 1), change), (change, None)] if len(values) == 2 else [(date(2026, 1, 1), None)]
        for value, (first, last) in zip(values, bounds, strict=True):
            if value is not None:
                self.out.append(Attribute(f"a-{len(self.out)}", self.key, name, value, first, last))


def _layout(rng: random.Random, n: int) -> tuple[Dataset, dict, float]:
    key = f"emp-{n:08x}"
    start = date(2026, 10, 2) + timedelta(rng.randint(0, 6))  # starts on any weekday
    end = date(2026, 10, 24) + timedelta(rng.randint(0, 6))
    change = start + timedelta(rng.randint(3, (end - start).days - 3))  # any weekday, inside the range
    places = [rng.choice(list(PLACES)), rng.choice(list(PLACES))]
    attributes = _Rows(key)
    for name in sorted(set(PLACES[places[0]]) | set(PLACES[places[1]])):
        attributes.add(name, [PLACES[places[0]].get(name), PLACES[places[1]].get(name)], change)
    for name, options in CHOICES.items():
        values = [rng.choice(options), rng.choice(options)] if rng.random() < 0.3 else [rng.choice(options)]
        attributes.add(name, values, change)
    zones = [LOCATIONS[PLACES[p]["location_id"]].zone for p in places]
    shifts = _shifts(rng, key, start, end, zones, change)
    low = datetime.combine(start, time(0), tzinfo=zones[0])
    high = datetime.combine(end + timedelta(1), time(0), tzinfo=zones[1])
    worked = sum(max(0.0, (min(s.end, high) - max(s.start, low)).total_seconds() / 3600) for s in shifts)
    raw = {"employee_key": key, "range": {"from": start.isoformat(), "to": end.isoformat()}, "general_holidays": [],
           "claimed_overtime_hours": None, "policy": None}
    return Dataset(tuple(shifts), tuple(attributes.out), LOCATIONS), raw, worked


def _shifts(rng: random.Random, key: str, start: date, end: date, zones: list, change: date) -> list[Shift]:
    """Up to 14 shifts of 1 to 24 hours; the first three start next to an edge of the range."""
    out: list[Shift] = []
    for i in range(rng.randint(0, 14)):
        edges = [start - timedelta(1), start, end, end + timedelta(1)]
        day = rng.choice(edges if i < 3 else [start + timedelta(k) for k in range((end - start).days + 1)])
        zone = zones[0] if day < change else zones[1]
        first = datetime.combine(day, time(rng.randint(0, 23), rng.choice([0, 30])), tzinfo=zone).astimezone(UTC)
        last = first + timedelta(minutes=30 * rng.randint(2, 48))
        if not any(s.start < last and first < s.end for s in out):
            out.append(Shift(f"s-{i}", key, first, last))
    return out


def test_generated_layouts_conserve_hours(bc_ports):
    rng = random.Random(SEED)
    for n in range(LAYOUTS):
        data, raw, worked = _layout(rng, n)
        result = run_dataset(data, raw, bc_ports)
        try:
            _conserved(result, worked)
        except AssertionError as error:
            pytest.fail(f"layout {n}: {json.dumps(result['hours'])} against {worked}: {error}")
