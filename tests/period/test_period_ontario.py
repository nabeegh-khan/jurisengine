"""DESIGN 5.20 tests 1, 5, 6 (Ontario), 7 (Ontario), 11 and 14, on the memory adapter."""
from datetime import date

from period_records import ontario

from jurisengine.period import calculate


def spans(result):
    return [(p["start"], p["end"]) for p in result["periods"]]


def overtime(result):
    return {(p["start"], p["end"]): p["overtime"]["total"] for p in result["periods"]}


def test_1_ontario_month_starts_mid_week(ports):
    result = calculate(ontario(), ports)
    assert result["status"] == "PARTIAL"
    assert result["jurisdiction"] == "CA-ON"
    assert overtime(result) == {
        ("2026-10-04", "2026-10-10"): 1,
        ("2026-10-11", "2026-10-17"): 3.5,
        ("2026-10-18", "2026-10-24"): 2,
        ("2026-10-25", "2026-10-31"): 3,
    }
    assert [p["hours_worked"] for p in result["periods"]] == [45, 47.5, 46, 47]
    total = result["total_overtime_hours"]
    assert (total["by_rate"], total["total"]) == ({"1.5": 9.5}, 9.5)
    assert total["rates"] == {"1.5": "one and one-half times"}  # the rate in the text's own words
    assert all("on-esa-2000:s22(1)" in p["section_ids"] for p in result["periods"])
    assert all("ESA 2000, s. 22(1)" in p["citations"] for p in result["periods"])
    [gap] = result["gaps"]
    assert (gap["start"], gap["end"], gap["kind"]) == ("2026-09-27", "2026-10-03", "partial_week")
    assert "needs the full week's hours" in gap["reason"]


def test_1_quotes_are_verbatim_and_week_definition_cited(ports):
    result = calculate(ontario(), ports)
    assert "ESA 2000, s. 22(1)" in result["quotes"]
    assert "in excess of 44 hours in each work week" in result["quotes"]["ESA 2000, s. 22(1)"]
    assert "ESA 2000, s. 1(1)" in result["quotes"]
    for citation, quote in result["quotes"].items():
        assert quote, citation
    s22 = ports.provision_text("on-esa-2000:s22(1)", date(2026, 10, 31))
    assert result["quotes"]["ESA 2000, s. 22(1)"] == s22


def test_5_three_days_refused_no_whole_period(ports):
    result = calculate(ontario(range={"from": "2026-10-06", "to": "2026-10-08"}), ports)
    assert result["status"] == "REFUSED"
    assert result["reason_code"] == "NO_PERIOD_COMPUTED"
    assert [(g["start"], g["end"], g["kind"]) for g in result["gaps"]] == [
        ("2026-10-04", "2026-10-10", "partial_week")]
    assert result["periods"] == []


def test_6_ontario_missing_week_start(ports):
    result = calculate(ontario(work_week_start=None), ports)
    assert (result["status"], result["reason_code"]) == ("REFUSED", "MISSING_PARAMETER:work_week_start")


def test_7_weekly_totals_compute_in_ontario(ports):
    record = ontario(daily_hours=None, weekly_totals={"2026-10-04": 45},
                     range={"from": "2026-10-04", "to": "2026-10-10"}, claimed_overtime_hours=None)
    result = calculate(record, ports)
    assert result["status"] == "COMPUTED"
    assert overtime(result) == {("2026-10-04", "2026-10-10"): 1}


def test_11_manager_not_applicable_no_period_computed(ports):
    result = calculate(ontario(role="manager"), ports)
    assert (result["status"], result["reason_code"]) == ("REFUSED", "NOT_APPLICABLE")
    assert result["exemption"]["provision"] == "O. Reg. 285/01, s. 8(b)"
    assert result["periods"] == []


def test_11_analyst_without_review_not_covered(ports):
    result = calculate(ontario(exemption_review=None), ports)
    assert (result["status"], result["reason_code"]) == ("REFUSED", "NOT_COVERED:exemption_check")
    assert result["detail"]["regulation"] == "O. Reg. 285/01"
    assert result["periods"] == []


def test_11_role_missing(ports):
    result = calculate(ontario(role=None), ports)
    assert (result["status"], result["reason_code"]) == ("REFUSED", "MISSING_PARAMETER:role")


def test_11_review_is_reported_as_the_records_assertion(ports):
    result = calculate(ontario(), ports)
    assert result["exemption"]["line"] == ("Exemption check: asserted by the record (payroll, 2026-11-02), "
                                           "not checked by the engine against O. Reg. 285/01.")


def test_14_missing_day_is_a_gap(ports):
    record = ontario()
    del record["daily_hours"]["2026-10-14"]
    result = calculate(record, ports)
    assert ("2026-10-11", "2026-10-17") not in spans(result)
    gap = next(g for g in result["gaps"] if g["start"] == "2026-10-11")
    assert gap["kind"] == "missing_days"
    assert gap["reason"] == "missing days: 2026-10-14"
    assert result["total_overtime_hours"]["total"] == 6


def test_hours_outside_a_day_are_rejected(ports):
    record = ontario()
    record["daily_hours"]["2026-10-05"] = 25
    result = calculate(record, ports)
    assert (result["status"], result["reason_code"]) == ("REFUSED", "INVALID_INPUT:daily_hours")


def test_unresolved_jurisdiction_refuses_with_clarify_codes(ports):
    record = ontario(facts={"employments": [], "residences": [], "presences": []})
    record["worker"] = {"name": "X", "person_id": None, "employer_id": None}
    result = calculate(record, ports)
    assert (result["status"], result["reason_code"]) == ("REFUSED", "JURISDICTION_UNRESOLVED")
    assert result["detail"]["clarify"] == ["work_location"]


def test_range_before_the_window_refuses(ports):
    record = ontario(range={"from": "2025-10-01", "to": "2025-10-31"})
    result = calculate(record, ports)
    assert (result["status"], result["reason_code"]) == ("REFUSED", "OUTSIDE_CONSOLIDATION")
