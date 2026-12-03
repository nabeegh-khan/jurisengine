"""DESIGN 5.21 test 9: Dataset D is checked on load, and every problem in a file is reported at once."""
from shift_helpers import DATA, PRIYA, month, request, shift_rows, write_dataset

from jurisengine.shifts.run import run

KEY = "emp-0f0f0f01"
ATTRIBUTES = [
    ["a-1", KEY, "location_id", "l-tor", "2026-01-01", "", ""],
    ["a-2", KEY, "federal_work", "false", "2026-01-01", "", ""],
    ["a-3", KEY, "role", "analyst", "2026-01-01", "", ""],
    ["a-4", KEY, "work_week_start", "sunday", "2026-01-01", "", ""],
]
GOOD_SHIFT = ["s-1", KEY, "2026-10-05T09:00:00-04:00", "2026-10-05T17:00:00-04:00", ""]


def week(key=KEY):
    return request(key, "2026-10-04", "2026-10-10")


def refused(result):
    return result["status"], result["reason_code"]


def test_9_a_timestamp_without_an_offset_is_rejected(tmp_path, ports):
    folder = write_dataset(tmp_path, [["s-1", KEY, "2026-10-05T09:00:00", "2026-10-05T17:00:00-04:00", ""]], ATTRIBUTES)
    result = run(folder, week(), ports)
    assert refused(result) == ("REFUSED", "INVALID_INPUT:shift.start")
    assert result["message"].startswith("INVALID_INPUT: shift.start: ")
    assert "s-1" in result["message"]


def test_9_overlapping_attribute_rows_are_rejected(tmp_path, ports):
    overlap = ATTRIBUTES + [["a-5", KEY, "role", "manager", "2026-06-01", "", ""]]
    result = run(write_dataset(tmp_path, [GOOD_SHIFT], overlap), week(), ports)
    assert refused(result) == ("REFUSED", "INVALID_INPUT:attribute.role")
    assert "a-3" in result["message"] and "a-5" in result["message"]


def test_9_a_superseded_attribute_row_is_not_an_overlap(tmp_path, ports):
    corrected = ATTRIBUTES + [["a-5", KEY, "role", "manager", "2026-01-01", "", "a-3"]]
    result = run(write_dataset(tmp_path, [GOOD_SHIFT], corrected), week(), ports)
    assert result["reason_code"] == "NOT_APPLICABLE"  # the newer row (manager) is the one used


def test_9_the_newer_shift_row_is_used_and_the_trace_names_it(ports):
    [correction] = [r for r in shift_rows(PRIYA) if r["supersedes"]]
    result = run(DATA, month(PRIYA), ports)
    used = {row for s in result["trace"]["segments"] for d in s["days"] for row in d["shift_rows"]}
    assert correction["row_id"] in used
    assert correction["supersedes"] not in used
    october_6 = next(d for s in result["segments"] for d in s["days"] if d["date"] == "2026-10-06")
    assert october_6["hours"] == 9  # DESIGN 5.20 test 1: Tue 6 Oct, 9 hours


def test_9_a_shift_over_24_hours_is_rejected(tmp_path, ports):
    long = ["s-1", KEY, "2026-10-05T09:00:00-04:00", "2026-10-06T09:30:00-04:00", ""]
    result = run(write_dataset(tmp_path, [long], ATTRIBUTES), week(), ports)
    assert refused(result) == ("REFUSED", "INVALID_INPUT:shift.end")


def test_9_an_unknown_employee_key_is_rejected(ports):
    result = run(DATA, week("emp-ffffffff"), ports)
    assert refused(result) == ("REFUSED", "INVALID_INPUT:employee_key")


def test_9_every_problem_in_a_file_is_reported_at_once(tmp_path, ports):
    bad = [["s-1", KEY, "2026-10-05T09:00:00", "2026-10-05T17:00:00-04:00", ""],
           ["s-2", KEY, "2026-10-06T09:00:00-04:00", "2026-10-07T10:00:00-04:00", ""]]
    result = run(write_dataset(tmp_path, bad, ATTRIBUTES), week(), ports)
    assert result["reason_code"] == "INVALID_INPUT:shift.start"
    fields = [p["field"] for p in result["detail"]["problems"]]
    assert fields == ["shift.start", "shift.end"]
    assert "s-1" in result["message"] and "s-2" in result["message"]


def test_9_a_malformed_employee_key_is_rejected(tmp_path, ports):
    shifts = [["s-1", "emp-XYZ", "2026-10-05T09:00:00-04:00", "2026-10-05T17:00:00-04:00", ""]]
    result = run(write_dataset(tmp_path, shifts, ATTRIBUTES), week(), ports)
    assert result["reason_code"] == "INVALID_INPUT:shift.employee_key"
