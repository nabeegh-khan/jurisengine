"""DESIGN 5.21, After verifier pass 1: each test kills one fault found by the verifier. Figures are
hand-computed in the docstrings."""
from shift_helpers import (
    ALBERTA_FARM,
    BC_AT_MIDNIGHT,
    BC_INNER_NEXT_WEEK,
    CANADA_NO_STRADDLE,
    CANADA_STRADDLE,
    DATA,
    ONTARIO_DAY_START_ROW,
    ONTARIO_WEEK_AT_SIX,
    WEEK_START_CHANGE,
    attribute_row,
    days,
    periods,
    request,
    shift_rows,
)

from jurisengine.shifts.run import run

STRADDLE = "a CLC s. 166 day crosses the s. 166 week boundary"


def test_canada_hours_between_midnight_saturday_and_day_start_make_both_weeks_gaps(ports):
    """day_start 06:00; Sat 10 Oct 22:00 to Sun 06:00 and Sun 06:00 to Mon 06:00. Sun 00:00-06:00
    belongs to Saturday's s. 166 day but to the next s. 166 week: 4-10 and 11-17 Oct are gaps.
    (Before the fix Sunday's day held 30 hours.)"""
    result = run(DATA, request(CANADA_STRADDLE, "2026-10-04", "2026-10-17"), ports)
    straddles = [g for g in result["gaps"] if g["reason"] == STRADDLE]
    assert [(g["start"], g["end"]) for g in straddles] == [("2026-10-04", "2026-10-17")]
    assert (result["status"], result["reason_code"]) == ("REFUSED", "NO_PERIOD_COMPUTED")
    assert periods(result) == {}


def test_canada_week_cut_at_midnight_saturday_computes_without_straddling_hours(ports):
    """day_start 06:00; Sat 22:00-24:00 (2 h, Saturday's day) and Sun 06:00 to Mon 06:00 (24 h,
    Sunday's day). Week 4-10: 2 h, standard min(40, 2) = 2, overtime 0. Week 11-17: 24 h,
    standard min(40, 8) = 8, overtime 16."""
    result = run(DATA, request(CANADA_NO_STRADDLE, "2026-10-04", "2026-10-17"), ports)
    assert result["status"] == "COMPUTED"
    found = days(result)
    assert (found["2026-10-10"], found["2026-10-11"]) == (2, 24)
    assert periods(result) == {("2026-10-04", "2026-10-10"): 0, ("2026-10-11", "2026-10-17"): 16}


def test_bc_inner_shift_makes_both_weeks_it_touches_gaps(bc_ports):
    """Outer Sat 10 Oct 22:00 to Sun 03:00 (Saturday's week, 4-10 Oct); inner Sun 04:00-05:00
    (Sunday's week, 11-17 Oct): both weeks are one gap."""
    result = run(DATA, request(BC_INNER_NEXT_WEEK, "2026-10-04", "2026-10-17"), bc_ports)
    outer, inner = (r["row_id"] for r in shift_rows(BC_INNER_NEXT_WEEK))
    [gap] = [g for g in result["gaps"] if g["kind"] == "shift_day"]
    assert (gap["start"], gap["end"], gap["rows"]) == ("2026-10-04", "2026-10-17", [outer, inner])
    assert periods(result) == {}


def test_bc_shift_ending_exactly_at_midnight_stays_on_its_day(bc_ports):
    """Thu 22:00-24:00 does not continue over midnight: Thursday 2, Friday 1, no gap."""
    result = run(DATA, request(BC_AT_MIDNIGHT, "2026-10-04", "2026-10-10"), bc_ports)
    assert result["status"] == "COMPUTED"
    assert (days(result)["2026-10-08"], days(result)["2026-10-09"]) == (2, 1)
    assert result["gaps"] == []


def test_ontario_day_lengths_use_midnight_not_a_day_start_row(ports):
    """Clocks go forward at 02:00 on Sun 8 Mar 2026: Ontario's calendar day of 8 Mar has 23 hours.
    A day_start_time row of 06:00 would move the short day to 7 Mar."""
    result = run(DATA, request(ONTARIO_DAY_START_ROW, "2026-03-01", "2026-03-14"), ports)
    assert "2026-03-08: clock change; the day had 23 hours" in result["notes"]
    assert not [n for n in result["notes"] if n.startswith("2026-03-07")]


def test_exempt_alberta_record_without_day_start_refuses_not_applicable(ports):
    """Exemptions run before any allocation: farm_or_ranch true refuses NOT_APPLICABLE (s. 2.1(1)(b)),
    not MISSING_PARAMETER:day_start_time."""
    result = run(DATA, request(ALBERTA_FARM, "2026-10-04", "2026-10-10"), ports)
    assert (result["status"], result["reason_code"]) == ("REFUSED", "NOT_APPLICABLE")
    assert "AB ESC, s. 2.1(1)(b)" in result["message"]


def test_ontario_hours_before_work_week_start_time_go_to_the_previous_week(ports):
    """Week starts Sunday 06:00; Sun 11 Oct 02:00-05:00 (3 h) belongs to Saturday 10 Oct, week 4-10."""
    result = run(DATA, request(ONTARIO_WEEK_AT_SIX, "2026-10-04", "2026-10-17"), ports)
    assert (days(result)["2026-10-10"], days(result)["2026-10-11"]) == (3, 0)
    worked = {(p["start"], p["end"]): p["hours_worked"] for s in result["segments"] for p in s["result"]["periods"]}
    assert worked == {("2026-10-04", "2026-10-10"): 3, ("2026-10-11", "2026-10-17"): 0}


def test_week_start_change_on_one_sides_boundary_only_is_a_gap(ports):
    """Sunday weeks until Sat 17 Oct, Monday weeks from Sun 18 Oct: 18 Oct starts a Sunday week but
    not a Monday week, so the change falls inside a week. Gap: Sun 11 Oct to Sun 18 Oct."""
    result = run(DATA, request(WEEK_START_CHANGE, "2026-10-04", "2026-10-31", ["2026-10-12"]), ports)
    monday = attribute_row(WEEK_START_CHANGE, "work_week_start", "monday")
    [gap] = [g for g in result["gaps"] if g["kind"] == "attribute_change"]
    assert (gap["start"], gap["end"]) == ("2026-10-11", "2026-10-18")
    assert gap["reason"] == f"attribute work_week_start changed on 2026-10-18 (row {monday}); the week needs one rule"
