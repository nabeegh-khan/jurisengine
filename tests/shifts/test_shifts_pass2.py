"""DESIGN 5.21, After verifier pass 2: allocation once over the range, boundary windows, overlapping
shifts, a day over its length, the 5.20 note replaced, no raw values. Figures in the docstrings."""
import json

from shift_helpers import (
    ALBERTA_DAY_START_MOVES,
    BC_DAY_STACKS,
    CANADA_DAY_START_MOVES,
    CANADA_ROLE_AT_WEEK,
    CANADA_STRADDLE,
    DATA,
    ONTARIO_TO_ALBERTA_NIGHT,
    PRIYA,
    month,
    periods,
    request,
    rows,
    shift_rows,
    write_dataset,
)

from jurisengine.shifts.run import run

STRADDLE = "a CLC s. 166 day crosses the s. 166 week boundary"
KEY = "emp-0d0d0d01"
ATTRIBUTES = [["a-1", KEY, "location_id", "l-tor", "2026-01-01", "", ""],
              ["a-2", KEY, "federal_work", "false", "2026-01-01", "", ""],
              ["a-3", KEY, "role", "analyst", "2026-01-01", "", ""],
              ["a-4", KEY, "work_week_start", "sunday", "2026-01-01", "", ""],
              ["a-5", KEY, "exemption_review",
               json.dumps({"instrument": "O. Reg. 285/01", "result": "not_exempt", "by": "payroll"}), "2026-01-01", "", ""]]


def spans(result, kind=None):
    return [(g["start"], g["end"]) for g in result["gaps"] if kind is None or g["kind"] == kind]


def test_a_canada_day_start_change_window_makes_both_weeks_gaps(ports):
    """day_start 00:00 until Sat 10 Oct, 06:00 from Sun 11 Oct: Sun 00:00-06:00 belongs to neither
    rule. A shift Sun 01:00-05:00 (4 h) lies in it: 4-10 and 11-17 Oct are gaps."""
    result = run(DATA, request(CANADA_DAY_START_MOVES, "2026-10-04", "2026-10-17"), ports)
    [gap] = [g for g in result["gaps"] if g["kind"] == "boundary_window"]
    assert (gap["start"], gap["end"]) == ("2026-10-04", "2026-10-17")
    assert gap["reason"] == "hours between the row a-0148 and row a-0149 boundaries"  # day_start_time rows
    assert (result["status"], result["reason_code"]) == ("REFUSED", "NO_PERIOD_COMPUTED")


def test_e_alberta_day_start_change_window_makes_both_weeks_gaps(ports):
    result = run(DATA, request(ALBERTA_DAY_START_MOVES, "2026-10-04", "2026-10-17"), ports)
    [gap] = [g for g in result["gaps"] if g["kind"] == "boundary_window"]
    assert (gap["start"], gap["end"]) == ("2026-10-04", "2026-10-17")
    assert gap["reason"] == "hours between the row a-0157 and row a-0158 boundaries"
    assert periods(result) == {}


def test_f_ontario_to_alberta_window_makes_both_weeks_gaps(ports):
    """Ontario's week ends at Toronto midnight (Sun 04:00 UTC); Alberta's day begins at Edmonton
    midnight (Sun 06:00 UTC). Sat 22:00 to Sun 02:00 Toronto puts 2 h in that window: 11-24 Oct are gaps."""
    result = run(DATA, request(ONTARIO_TO_ALBERTA_NIGHT, "2026-10-11", "2026-10-24"), ports)
    [gap] = [g for g in result["gaps"] if g["kind"] == "boundary_window"]
    assert (gap["start"], gap["end"]) == ("2026-10-11", "2026-10-24")
    assert gap["reason"] == "hours between the row a-0159 and rows a-0160, a-0167 boundaries"  # location, day start
    assert periods(result) == {}


def test_d_straddle_gap_covers_both_weeks_across_a_segment_boundary(ports):
    """day_start 06:00 and a role change on Sun 11 Oct: Sat 22:00 to Sun 04:00 has 4 h past midnight
    Saturday. The gap covers 4-17 Oct even though the segments split on 11 Oct."""
    result = run(DATA, request(CANADA_ROLE_AT_WEEK, "2026-10-04", "2026-10-17"), ports)
    assert spans(result, "day_week_boundary") == [("2026-10-04", "2026-10-17")]
    assert periods(result) == {}


def test_l_range_starting_sunday_with_straddle_hours_is_a_gap(ports):
    """Range 11-17 Oct; Sun 00:00-06:00 (6 h) belongs to Saturday's s. 166 day: the week is a gap, and
    the week before, outside the range, is listed as a partial week."""
    result = run(DATA, request(CANADA_STRADDLE, "2026-10-11", "2026-10-17"), ports)
    assert spans(result, "day_week_boundary") == [("2026-10-11", "2026-10-17")]
    assert ("2026-10-04", "2026-10-10") in spans(result, "partial_week")
    assert periods(result) == {}


def test_bc_day_over_its_length_is_a_gap_naming_the_rows(bc_ports):
    """Sat 00:00-12:00 (day (a), 12 h) and Sat 13:00 to Sun 12:00 (day (b), 23 h) put 35 h on Saturday:
    week 4-10 is a gap naming both rows; week 11-17 computes with 0 h."""
    result = run(DATA, request(BC_DAY_STACKS, "2026-10-04", "2026-10-17"), bc_ports)
    first, second = (r["row_id"] for r in shift_rows(BC_DAY_STACKS))
    [gap] = [g for g in result["gaps"] if g["kind"] == "day_over_length"]
    assert (gap["start"], gap["end"], gap["rows"]) == ("2026-10-04", "2026-10-10", [first, second])
    assert result["status"] == "PARTIAL"
    assert periods(result) == {("2026-10-11", "2026-10-17"): 0}


def test_the_520_note_on_shifts_over_midnight_is_replaced(ports):
    result = run(DATA, month(PRIYA, claimed=14), ports)
    for segment in result["segments"]:
        assert not [n for n in segment["result"]["notes"] if "attributed by the record" in n]
        assert [n for n in segment["result"]["notes"] if "split by the engine" in n]


def test_overlapping_shifts_are_rejected_naming_both_rows(tmp_path, ports):
    same = ["2026-10-05T09:00:00-04:00", "2026-10-05T17:00:00-04:00"]
    folder = write_dataset(tmp_path, [["s-1", KEY, *same, ""], ["s-2", KEY, *same, ""]], ATTRIBUTES)
    result = run(folder, request(KEY, "2026-10-04", "2026-10-10"), ports)
    assert result["reason_code"] == "INVALID_INPUT:shift.start"
    assert "s-1" in result["message"] and "s-2" in result["message"]


def _private() -> list[str]:
    return [v for p in rows("person_private.csv") for k, v in p.items() if k != "employee_key"]


def test_a_supersedes_cell_is_not_echoed(tmp_path, ports):
    planted = _private()[0]
    shift = ["s-1", KEY, "2026-10-05T09:00:00-04:00", "2026-10-05T17:00:00-04:00", planted]
    result = run(write_dataset(tmp_path, [shift], ATTRIBUTES), request(KEY, "2026-10-04", "2026-10-10"), ports)
    assert result["reason_code"] == "INVALID_INPUT:shift.supersedes"
    assert planted not in json.dumps(result, ensure_ascii=False, default=str)
    assert "shift.csv row s-1, column supersedes" in result["message"]


def test_an_extra_key_in_exemption_review_is_not_echoed(tmp_path, ports):
    planted = _private()[1]
    review = json.dumps({"instrument": "O. Reg. 285/01", "result": "not_exempt", "by": "payroll", "note": planted})
    attributes = ATTRIBUTES[:4] + [["a-5", KEY, "exemption_review", review, "2026-01-01", "", ""]]
    shift = ["s-1", KEY, "2026-10-05T09:00:00-04:00", "2026-10-05T17:00:00-04:00", ""]
    result = run(write_dataset(tmp_path, [shift], attributes), request(KEY, "2026-10-04", "2026-10-10"), ports)
    assert result["status"] == "COMPUTED"
    assert planted not in json.dumps(result, ensure_ascii=False, default=str)
    assert result["segments"][0]["result"]["exemption"]["review"] == {
        "instrument": "O. Reg. 285/01", "result": "not_exempt", "by": "attribute.csv row a-5"}


def test_a_request_holiday_value_is_not_echoed(ports):
    planted = _private()[2]
    result = run(DATA, request(PRIYA, "2026-10-01", "2026-10-31", [planted]), ports)
    assert result["reason_code"] == "INVALID_INPUT:general_holidays"
    assert planted not in json.dumps(result, ensure_ascii=False, default=str)


def test_field_names_appear_once_in_a_message(tmp_path, ports):
    bad = [["s-1", KEY, "2026-10-05T09:00:00", "2026-10-05T17:00:00-04:00", ""],
           ["s-2", KEY, "2026-10-06T09:00:00-04:00", "2026-10-07T10:00:00-04:00", ""]]
    result = run(write_dataset(tmp_path, bad, ATTRIBUTES), request(KEY, "2026-10-04", "2026-10-10"), ports)
    assert result["message"].count("shift.start") == 1, result["message"]
    missing = run(DATA, request("emp-1a2b3c07", "2026-10-04", "2026-10-10"), ports)
    assert missing["message"].count("day_start_time") == 1
