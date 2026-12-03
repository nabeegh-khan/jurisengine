"""DESIGN 5.21 tests 1, 2, 3 and 12: shifts split at each jurisdiction's statutory day."""
from shift_helpers import (
    BC_CONTINUOUS,
    BC_INSIDE,
    CANADA_MIDNIGHT,
    CANADA_SIX,
    CANADA_WEEKEND,
    CLOCK_CHANGE,
    CLOCK_CHANGE_FULL,
    DATA,
    days,
    periods,
    request,
    shift_rows,
)

from jurisengine.shifts.run import run


def test_1_cross_midnight_canada_day_start_midnight(ports):
    result = run(DATA, request(CANADA_MIDNIGHT, "2026-10-04", "2026-10-10"), ports)
    assert result["status"] == "COMPUTED"
    assert days(result) == {"2026-10-04": 0, "2026-10-05": 8, "2026-10-06": 8, "2026-10-07": 8,
                            "2026-10-08": 10, "2026-10-09": 10, "2026-10-10": 0}
    [segment] = result["segments"]
    assert segment["jurisdiction"] == "CA"
    [week] = segment["result"]["periods"]
    assert week["hours_worked"] == 44
    assert week["figures"]["standard"] == 40
    assert week["overtime"]["total"] == 4
    assert result["total_overtime_hours"]["total"] == 4


def test_1_each_day_line_cites_clc_s166_day(ports):
    result = run(DATA, request(CANADA_MIDNIGHT, "2026-10-04", "2026-10-10"), ports)
    lines = {d["date"]: d for d in result["segments"][0]["days"]}
    rows = {r["start"]: r["row_id"] for r in shift_rows(CANADA_MIDNIGHT)}
    thursday, friday = lines["2026-10-08"], lines["2026-10-09"]
    assert rows["2026-10-08T22:00:00-04:00"] in thursday["shift_rows"]  # Thu 22:00-24:00 to Thursday
    assert rows["2026-10-09T01:00:00-04:00"] in friday["shift_rows"]    # Fri 01:00-03:00 to Friday
    for line in lines.values():
        assert (line["citation"], line["term"], line["section_id"]) == ("CLC, s. 166", "day", "ca-clc-1985:s166")


def test_1_day_start_six_moves_hours_between_days(ports):
    result = run(DATA, request(CANADA_SIX, "2026-10-04", "2026-10-10"), ports)
    found = days(result)
    assert (found["2026-10-08"], found["2026-10-09"]) == (12, 8)
    assert periods(result) == {("2026-10-04", "2026-10-10"): 4}


def test_2_week_boundary_canada(ports):
    result = run(DATA, request(CANADA_WEEKEND, "2026-10-04", "2026-10-17"), ports)
    found = days(result)
    assert (found["2026-10-10"], found["2026-10-11"]) == (2, 2)
    worked = {(p["start"], p["end"]): p["hours_worked"] for s in result["segments"] for p in s["result"]["periods"]}
    assert worked == {("2026-10-04", "2026-10-10"): 2, ("2026-10-11", "2026-10-17"): 2}


def test_3_bc_continuous_shift_goes_to_the_day_it_starts(bc_ports):
    result = run(DATA, request(BC_CONTINUOUS, "2026-10-04", "2026-10-10"), bc_ports)
    assert result["status"] == "COMPUTED"
    assert days(result)["2026-10-08"] == 5
    assert days(result)["2026-10-09"] == 0
    line = next(d for d in result["segments"][0]["days"] if d["date"] == "2026-10-08")
    assert (line["citation"], line["term"]) == ("BC ESA, s. 1(1)", "day")


def test_3_bc_shift_inside_the_s1_day_is_a_gap_naming_both_rows(bc_ports):
    result = run(DATA, request(BC_INSIDE, "2026-10-04", "2026-10-10"), bc_ports)
    outer, inner = (r["row_id"] for r in shift_rows(BC_INSIDE))
    gaps = [g for g in result["gaps"] if g["kind"] == "shift_day"]
    assert [(g["start"], g["end"]) for g in gaps] == [("2026-10-04", "2026-10-10")]
    assert gaps[0]["reason"] == f"shift {inner} inside the s. 1 day of shift {outer}"
    assert gaps[0]["rows"] == [outer, inner]
    assert (result["status"], result["reason_code"]) == ("REFUSED", "NO_PERIOD_COMPUTED")
    assert periods(result) == {}


def test_12_clock_change_canada(ports):
    result = run(DATA, request(CLOCK_CHANGE, "2026-11-01", "2026-11-07"), ports)
    assert result["status"] == "COMPUTED"
    assert days(result)["2026-11-01"] == 5
    assert "2026-11-01: clock change; the day had 25 hours" in result["notes"]


def test_12_a_whole_clock_change_day_has_25_hours(ports):
    """DESIGN 5.21, Found in the build: from shifts, the day's limit is its elapsed length (25 on
    1 Nov 2026 in Toronto), not 24. Shifts 00:00-12:00 (13 elapsed) and 12:00-24:00 (12).
    Hand-computed: week 1 to 7 Nov = 25, standard min(40, min(25, 8)) = 8, overtime 17."""
    result = run(DATA, request(CLOCK_CHANGE_FULL, "2026-11-01", "2026-11-07"), ports)
    assert result["status"] == "COMPUTED", result["message"]
    assert days(result)["2026-11-01"] == 25
    assert "2026-11-01: clock change; the day had 25 hours" in result["notes"]
    assert periods(result) == {("2026-11-01", "2026-11-07"): 17}
