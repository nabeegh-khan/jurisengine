"""DESIGN 5.21, After verifier pass 3: BC day (a) and day (b) on one date, hours attributed outside
the range, the account of an exempt segment, rows named in gaps and the trace, a bad averaging cell."""
import json

from shift_helpers import (
    BC_A_AND_B,
    BC_EDGE,
    DATA,
    ONTARIO_EDGE,
    ROLE_CHANGE,
    days,
    month,
    periods,
    request,
    shift_rows,
    write_dataset,
)

from jurisengine.shifts.run import run

KEY = "emp-0c0c0c01"
REVIEW = json.dumps({"instrument": "O. Reg. 285/01", "result": "not_exempt", "by": "payroll"})
ONTARIO = [["a-1", KEY, "location_id", "l-tor", "2026-01-01", "", ""],
           ["a-2", KEY, "federal_work", "false", "2026-01-01", "", ""],
           ["a-3", KEY, "role", "analyst", "2026-01-01", "", ""],
           ["a-4", KEY, "work_week_start", "sunday", "2026-01-01", "", ""],
           ["a-5", KEY, "exemption_review", REVIEW, "2026-01-01", "", ""]]
SHIFT = [["s-1", KEY, "2026-10-05T09:00:00-04:00", "2026-10-05T17:00:00-04:00", ""]]


def test_bc_day_a_and_day_b_on_one_date_is_a_gap(bc_ports):
    """A Fri 9 Oct 08:00-16:00 (day (a)) and B Fri 20:00 to Sat 04:00 (day (b) from Friday). Before the
    fix Friday held 16 h with overtime 8; the Act does not say whether they share a day: 4-10 Oct is a gap."""
    result = run(DATA, request(BC_A_AND_B, "2026-10-04", "2026-10-10"), bc_ports)
    first, second = (r["row_id"] for r in shift_rows(BC_A_AND_B))
    [gap] = [g for g in result["gaps"] if g["kind"] == "shared_day"]
    assert (gap["start"], gap["end"], gap["rows"]) == ("2026-10-04", "2026-10-10", [first, second])
    assert gap["reason"] == ("day (a) and day (b) shifts on 2026-10-09; the Act does not say whether they "
                             "share a day")
    assert periods(result) == {}


def test_ontario_hours_before_the_range_are_named_and_their_week_listed(ports):
    """Week starts Sunday 06:00; Sun 4 Oct 02:00-05:00 (3 h) belongs to Saturday 3 Oct, outside the
    range 4-10 Oct. The week 4-10 computes with 0 h; 27 Sep to 3 Oct is a partial week."""
    result = run(DATA, request(ONTARIO_EDGE, "2026-10-04", "2026-10-10"), ports)
    assert "3 hours worked on 2026-10-04 belong to 2026-10-03 (ESA 2000, s. 1(1))" in result["notes"]
    assert ("2026-09-27", "2026-10-03", "partial_week") in [(g["start"], g["end"], g["kind"]) for g in result["gaps"]]
    assert periods(result) == {("2026-10-04", "2026-10-10"): 0}


def test_bc_day_b_shift_from_the_evening_before_the_range_is_named(bc_ports):
    """Sat 3 Oct 22:00 to Sun 4 Oct 03:00: the 3 h of 4 Oct belong to 3 Oct under s. 1(1) day (b)."""
    result = run(DATA, request(BC_EDGE, "2026-10-04", "2026-10-10"), bc_ports)
    assert "3 hours worked on 2026-10-04 belong to 2026-10-03 (BC ESA, s. 1(1))" in result["notes"]
    assert ("2026-09-27", "2026-10-03", "partial_week") in [(g["start"], g["end"], g["kind"]) for g in result["gaps"]]
    assert days(result)["2026-10-04"] == 0


def test_the_account_shows_no_hours_for_an_exempt_segment(ports):
    """Role manager from 15 Oct: 18-31 Oct are NOT_APPLICABLE. Hours on 1-17 Oct only: 10 + 10 + 45 +
    47.5 = 112.5; computed 45 (week 4-10); the exempt weeks are listed without hours."""
    hours = run(DATA, month(ROLE_CHANGE), ports)["hours"]
    assert hours["in_range"] == 112.5
    assert hours["computed"] == 45
    assert hours["computed"] + hours["not_computed"] == hours["in_range"]
    assert hours["exempt"] == [{"start": "2026-10-18", "end": "2026-10-31", "reason_code": "NOT_APPLICABLE"}]


def test_the_trace_names_every_attribute_row_used(tmp_path, ports):
    attributes = ONTARIO + [["a-6", KEY, "employer_id", "e-1", "2026-01-01", "2026-10-07", ""],
                            ["a-7", KEY, "employer_id", "e-2", "2026-10-07", "", ""]]
    result = run(write_dataset(tmp_path, SHIFT, attributes), request(KEY, "2026-10-04", "2026-10-10"), ports)
    assert result["segments"][0]["attribute_rows"]["employer_id"] == ["a-6", "a-7"]
    assert result["trace"]["segments"][0]["attribute_rows"]["employer_id"] == ["a-6", "a-7"]


def test_a_malformed_averaging_cell_names_its_row(tmp_path, ports):
    attributes = ONTARIO + [["a-6", KEY, "averaging", json.dumps({"weeks": "two"}), "2026-01-01", "", ""]]
    result = run(write_dataset(tmp_path, SHIFT, attributes), request(KEY, "2026-10-04", "2026-10-10"), ports)
    assert result["reason_code"] == "INVALID_INPUT:attribute.averaging"
    assert "attribute.csv row a-6, column value" in result["message"]


def test_an_averaging_cell_the_rule_refuses_names_its_row(tmp_path, ports):
    """first_period_starts on a Monday when the week starts on Sunday: 5.20 refuses INVALID_INPUT:averaging."""
    cell = json.dumps({"weeks": 2, "first_period_starts": "2026-10-05"})
    attributes = ONTARIO + [["a-6", KEY, "averaging", cell, "2026-01-01", "", ""]]
    result = run(write_dataset(tmp_path, SHIFT, attributes), request(KEY, "2026-10-04", "2026-10-17"), ports)
    assert result["reason_code"] == "INVALID_INPUT:averaging"
    assert "attribute.csv row a-6, column value" in result["message"]
