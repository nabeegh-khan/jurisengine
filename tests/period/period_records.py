"""Records for the DESIGN 5.20 tests, typed in from the section's hand-computed cases.

October 2026 begins on a Thursday; Sunday 4 October starts the first whole Sunday week.
Every figure a test asserts is copied from DESIGN 5.20, never derived from the code. Monday 12
October is Thanksgiving, listed as a general holiday on every month record; records that are not
about holidays leave it unworked (5.20, Holidays)."""
import copy
from datetime import date, timedelta

OCT = date(2026, 10, 1)


def days(start: str, hours: list[float]) -> dict[str, float]:
    """Consecutive dates from `start`, one entry per hour figure."""
    first = date.fromisoformat(start)
    return {(first + timedelta(i)).isoformat(): h for i, h in enumerate(hours)}


def month(*weeks: list[float], head: list[float]) -> dict[str, float]:
    """1 to 3 October (`head`, Thu to Sat), then each Sunday-to-Saturday week from 4 October."""
    out = days("2026-10-01", head)
    for n, week in enumerate(weeks):
        out.update(days((date(2026, 10, 4) + timedelta(7 * n)).isoformat(), week))
    return out


def base(person, employer, hours, review_instrument, **extra) -> dict:
    record = {
        "worker": {"name": "Test", "person_id": person, "employer_id": employer},
        "facts": None,
        "range": {"from": "2026-10-01", "to": "2026-10-31"},
        "work_week_start": "sunday",
        "daily_hours": hours,
        "weekly_totals": None,
        "general_holidays": ["2026-10-12"],
        "averaging": None,
        "banked_time_agreement": False,
        "role": "analyst",
        "exemption_review": {"instrument": review_instrument, "result": "not_exempt",
                             "by": "payroll, 2026-11-02"},
        "claimed_overtime_hours": None,
        "policy": None,
    }
    record.update(extra)
    return fit(record)


def fit(record: dict) -> dict:
    """Keep only the hours inside the record's range (dates outside it are refused)."""
    if record.get("daily_hours"):
        first, last = record["range"]["from"], record["range"]["to"]
        record["daily_hours"] = {d: h for d, h in record["daily_hours"].items() if first <= d <= last}
    return record


# Test 1: Ontario month, the demo record (Priya, p-ana/e-on).
ONTARIO_HOURS = month(
    [0, 9, 9, 9, 9, 9, 0],          # 4 to 10 Oct = 45, overtime 1
    [0, 0, 9.5, 9.5, 9.5, 9.5, 9.5],  # 11 to 17 Oct, Thanksgiving off = 47.5, overtime 3.5
    [0, 8, 8, 8, 8, 8, 6],          # 18 to 24 Oct = 46, overtime 2
    [0, 10, 10, 10, 10, 7, 0],      # 25 to 31 Oct = 47, overtime 3
    head=[10, 10, 0])


def ontario(**extra) -> dict:
    record = base("p-ana", "e-on", copy.deepcopy(ONTARIO_HOURS), "O. Reg. 285/01",
                  claimed_overtime_hours=14,
                  policy={"pre_approval_required": True, "pays_overtime_hours": None})
    record["worker"]["name"] = "Priya"
    record.update(extra)
    return fit(record)


def ontario_1b(**extra) -> dict:
    """Variant 1b: 9.5 on Thanksgiving and 0 on Sat 17 Oct; week 11 to 17 is a gap (s. 31)."""
    record = ontario(**extra)
    record["daily_hours"].update({"2026-10-12": 9.5, "2026-10-17": 0})
    return record


# Test 2: British Columbia month (p-ben/e-bc); the statute fixes the week.
BC_HOURS = month(
    [0, 10, 10, 10, 10, 10, 0],   # 4 to 10 Oct = 50: 10 at 1 1/2
    [8, 0, 13, 8, 8, 8, 8],       # 11 to 17 Oct, holiday off = 53: 12 at 1 1/2, 1 at double
    [0, 8, 8, 8, 8, 8, 0],        # 18 to 24 Oct = 40: 0
    [4, 8, 8, 8, 8, 8, 4],        # 25 to 31 Oct = 48: 8 at 1 1/2
    head=[8, 8, 0])


def bc(**extra) -> dict:
    record = base("p-ben", "e-bc", copy.deepcopy(BC_HOURS), "B.C. Reg. 396/95", work_week_start=None,
                  collective_agreement=False)
    record.update(extra)
    return fit(record)


# Test 3: Canada month (p-chen/e-bank, federal work); Thanksgiving is Monday 12 October.
CANADA_HOURS = month(
    [0, 9, 9, 9, 9, 9, 0],        # 4 to 10 Oct = 45: overtime 5
    [0, 8, 8, 8, 8, 8, 0],        # 11 to 17 Oct: holiday week, a gap
    [0, 10, 10, 10, 10, 0, 0],    # 18 to 24 Oct = 40: standard 32, overtime 8
    [0, 8, 8, 8, 8, 8, 8],        # 25 to 31 Oct = 48: overtime 8
    head=[8, 8, 0])
CANADA_REVIEW = "regulations under CLC, ss. 167(2)(b) and 175"


def canada(**extra) -> dict:
    record = base("p-chen", "e-bank", copy.deepcopy(CANADA_HOURS), CANADA_REVIEW,
                  work_week_start=None, modified_work_schedule=False)
    record.update(extra)
    return fit(record)


# Test 4: Alberta week, inline facts (all work in Alberta: the place_of_work_ab rule, DESIGN 5.1).
ALBERTA_FACTS = {
    "employments": [{"location_jurisdiction": "CA-AB", "federal_work": False, "hired_in": "CA-AB",
                     "effective_from": "2025-01-01", "effective_to": None}],
    "residences": [{"jurisdiction": "CA-AB", "kind": "residence", "effective_from": "2025-01-01",
                    "effective_to": None}],
    "presences": [{"jurisdiction": "CA-AB", "kind": "head_office", "effective_from": "2025-01-01",
                   "effective_to": None}],
}


def alberta(week: list[float], **extra) -> dict:
    record = base(None, None, days("2026-10-04", week), "Alta. Reg. 14/1997",
                  facts=copy.deepcopy(ALBERTA_FACTS), general_holidays=[], farm_or_ranch=False,
                  range={"from": "2026-10-04", "to": "2026-10-10"})
    record["worker"] = {"name": "Test", "person_id": None, "employer_id": None}
    record.update(extra)
    return fit(record)


# Test 8: Ontario averaging over two weeks from Sunday 4 October.
AVERAGING_HOURS = month(
    [0, 10, 10, 10, 10, 10, 0],   # 4 to 10 Oct = 50
    [0, 0, 8, 8, 8, 8, 6],        # 11 to 17 Oct, holiday off = 38: period 88 against 88, overtime 0
    [0, 10, 10, 10, 10, 6, 0],    # 18 to 24 Oct = 46
    [0, 10, 10, 10, 10, 6, 0],    # 25 to 31 Oct = 46: period 92 against 88, overtime 4
    head=[8, 8, 0])


def ontario_averaging(weeks: int = 2, **extra) -> dict:
    record = ontario(daily_hours=copy.deepcopy(AVERAGING_HOURS), claimed_overtime_hours=None, policy=None,
                     averaging={"weeks": weeks, "first_period_starts": "2026-10-04"})
    record.update(extra)
    return fit(record)
