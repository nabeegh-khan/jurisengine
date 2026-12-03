"""DESIGN 5.21 test 4: a missing statutory-day parameter refuses with the exact message."""
from shift_helpers import ALBERTA_NO_DAY, CANADA_NO_DAY, DATA, ONTARIO_NO_TIME, request

from jurisengine.shifts.run import run


def test_4_alberta_without_day_start_time(ports):
    result = run(DATA, request(ALBERTA_NO_DAY, "2026-10-04", "2026-10-10"), ports)
    assert (result["status"], result["reason_code"]) == ("REFUSED", "MISSING_PARAMETER:day_start_time")
    assert result["message"] == ("MISSING_PARAMETER: day_start_time for CA-AB (AB ESC, s. 1(1) 'work day'); "
                                 "needed to split 2026-10-04..2026-10-10")


def test_4_canada_without_day_start_time(ports):
    result = run(DATA, request(CANADA_NO_DAY, "2026-10-04", "2026-10-10"), ports)
    assert (result["status"], result["reason_code"]) == ("REFUSED", "MISSING_PARAMETER:day_start_time")
    assert result["message"] == ("MISSING_PARAMETER: day_start_time for CA (CLC, s. 166 'day'); "
                                 "needed to split 2026-10-04..2026-10-10")


def test_4_ontario_shift_over_the_week_boundary_without_its_hour(ports):
    result = run(DATA, request(ONTARIO_NO_TIME, "2026-10-04", "2026-10-17"), ports)
    assert (result["status"], result["reason_code"]) == ("REFUSED", "MISSING_PARAMETER:work_week_start_time")
    assert result["message"] == ("MISSING_PARAMETER: work_week_start_time for CA-ON (ESA 2000, s. 1(1) 'work week'); "
                                 "needed to split 2026-10-10T22:00-04:00..2026-10-11T02:00-04:00")


def test_4_the_segment_carries_the_same_refusal(ports):
    result = run(DATA, request(CANADA_NO_DAY, "2026-10-04", "2026-10-10"), ports)
    [segment] = result["segments"]
    assert segment["result"]["reason_code"] == "MISSING_PARAMETER:day_start_time"
    assert segment["result"]["message"] == result["message"]
    assert segment["days"] == []


def test_4_a_shift_outside_the_range_needs_no_week_hour(ports):
    """Found in self-review: the boundary shift of 10-11 Oct must not refuse a range that excludes it."""
    result = run(DATA, request(ONTARIO_NO_TIME, "2026-10-18", "2026-10-24"), ports)
    assert result["status"] == "COMPUTED"
    assert result["total_overtime_hours"]["total"] == 0
