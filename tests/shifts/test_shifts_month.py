"""DESIGN 5.21 tests 5, 6 and 7: an Ontario month from shifts, a role change inside a week, and a
location change on a week boundary. Hours are DESIGN 5.20 test 1's, one shift a day from 08:00."""
from shift_helpers import (
    DATA,
    MOVES_TO_ALBERTA,
    PRIYA,
    ROLE_CHANGE,
    attribute_row,
    month,
    periods,
    shift_rows,
)

from jurisengine.shifts.run import run


def test_5_ontario_month_from_shifts(ports):
    result = run(DATA, month(PRIYA, claimed=14), ports)
    assert result["status"] == "PARTIAL"
    [segment] = result["segments"]
    assert (segment["start"], segment["end"], segment["jurisdiction"]) == ("2026-10-01", "2026-10-31", "CA-ON")
    assert periods(result) == {("2026-10-04", "2026-10-10"): 1, ("2026-10-11", "2026-10-17"): 3.5,
                               ("2026-10-18", "2026-10-24"): 2, ("2026-10-25", "2026-10-31"): 3}
    assert result["total_overtime_hours"]["total"] == 9.5
    claim = result["claim"]
    assert (claim["claimed"], claim["required"], claim["difference"]) == (14, 9.5, 4.5)
    assert [(g["start"], g["end"], g["kind"]) for g in result["gaps"]] == [("2026-09-27", "2026-10-03", "partial_week")]


def test_5_the_trace_names_every_shift_row_used(ports):
    result = run(DATA, month(PRIYA, claimed=14), ports)
    superseded = {r["supersedes"] for r in shift_rows(PRIYA) if r["supersedes"]}
    current = {r["row_id"] for r in shift_rows(PRIYA)} - superseded
    named = {row for s in result["trace"]["segments"] for d in s["days"] for row in d["shift_rows"]}
    assert named == current


def test_6_role_change_mid_month(ports):
    result = run(DATA, month(ROLE_CHANGE), ports)
    assert result["status"] == "PARTIAL"
    assert periods(result) == {("2026-10-04", "2026-10-10"): 1}
    manager = attribute_row(ROLE_CHANGE, "role", "manager")
    changed = [g for g in result["gaps"] if g["kind"] == "attribute_change"]
    assert [(g["start"], g["end"]) for g in changed] == [("2026-10-11", "2026-10-17")]
    assert changed[0]["reason"] == f"attribute role changed on 2026-10-15 (row {manager}); the week needs one rule"
    late = result["segments"][-1]
    assert (late["start"], late["end"]) == ("2026-10-18", "2026-10-31")
    assert (late["result"]["status"], late["result"]["reason_code"]) == ("REFUSED", "NOT_APPLICABLE")
    assert late["result"]["detail"]["provision"] == "O. Reg. 285/01, s. 8(b)"
    assert late["days"] == [] and late["result"]["periods"] == []  # no hours computed
    assert result["total_overtime_hours"]["total"] == 1


def test_7_location_change_on_a_week_boundary(ports):
    result = run(DATA, month(MOVES_TO_ALBERTA), ports)
    assert [(s["start"], s["end"], s["jurisdiction"]) for s in result["segments"]] == [
        ("2026-10-01", "2026-10-17", "CA-ON"), ("2026-10-18", "2026-10-31", "CA-AB")]
    assert not [g for g in result["gaps"] if g["kind"] == "attribute_change"]
    assert periods(result) == {("2026-10-04", "2026-10-10"): 1, ("2026-10-11", "2026-10-17"): 3.5,
                               ("2026-10-18", "2026-10-24"): 2, ("2026-10-25", "2026-10-31"): 8}
    alberta = {p["start"]: p for p in result["segments"][1]["result"]["periods"]}
    assert alberta["2026-10-18"]["hours_worked"] == 46
    assert (alberta["2026-10-18"]["figures"]["daily"], alberta["2026-10-18"]["figures"]["weekly"]) == (0, 2)
    assert alberta["2026-10-25"]["hours_worked"] == 47
    assert (alberta["2026-10-25"]["figures"]["daily"], alberta["2026-10-25"]["figures"]["weekly"]) == (8, 3)
    assert result["total_overtime_hours"]["by_jurisdiction"] == {"CA-ON": 4.5, "CA-AB": 10}
