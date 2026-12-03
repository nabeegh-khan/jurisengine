"""DESIGN 5.20 tests 3 (Canada), 4 (Alberta) and 6 (Alberta)."""
from period_records import alberta, canada, days

from jurisengine.period import calculate


def test_3_canada_month(ports):
    result = calculate(canada(), ports)
    assert result["status"] == "PARTIAL"
    assert result["jurisdiction"] == "CA"
    weeks = {(p["start"], p["end"]): p for p in result["periods"]}
    assert set(weeks) == {("2026-10-04", "2026-10-10"), ("2026-10-18", "2026-10-24"),
                          ("2026-10-25", "2026-10-31")}
    first, third, fourth = (weeks[k] for k in sorted(weeks))
    assert (first["figures"]["standard"], first["overtime"]["total"]) == (40, 5)
    assert (third["figures"]["standard"], third["overtime"]["total"]) == (32, 8)
    assert fourth["overtime"]["total"] == 8
    assert result["total_overtime_hours"]["total"] == 21
    gaps = [(g["start"], g["end"], g["kind"]) for g in result["gaps"]]
    assert gaps == [("2026-09-27", "2026-10-03", "partial_week"), ("2026-10-11", "2026-10-17", "holiday")]
    holiday = result["gaps"][1]
    assert holiday["reason"] == "s. 169(3) holiday adjustment not computed"


def test_3_canada_without_holidays_refused(ports):
    result = calculate(canada(general_holidays=None), ports)
    assert (result["status"], result["reason_code"]) == ("REFUSED", "MISSING_PARAMETER:general_holidays")


def test_3_canada_reading_is_stated(ports):
    result = calculate(canada(), ports)
    assert any("reading" in note for note in result["notes"])


def test_4_alberta_daily_greater(ports):
    result = calculate(alberta([0, 12, 8, 8, 8, 8, 0]), ports)
    assert result["status"] == "COMPUTED"
    assert result["jurisdiction"] == "CA-AB"
    [week] = result["periods"]
    assert week["hours_worked"] == 44
    assert (week["figures"]["daily"], week["figures"]["weekly"]) == (4, 0)
    assert week["overtime"]["total"] == 4
    assert "ab-esc-2000:s21" in week["section_ids"]


def test_4_alberta_daily_greater_again(ports):
    result = calculate(alberta([0, 9.5, 9.5, 9.5, 9.5, 9.5, 0]), ports)
    [week] = result["periods"]
    assert (week["figures"]["daily"], week["figures"]["weekly"]) == (7.5, 3.5)
    assert week["overtime"]["total"] == 7.5


def test_4_alberta_holiday_worked_is_a_gap(ports):
    hours = {**days("2026-10-04", [0, 12, 8, 8, 8, 8, 0]), **days("2026-10-11", [0, 8, 8, 8, 8, 8, 0])}
    record = alberta([], daily_hours=hours, general_holidays=["2026-10-12"],
                     range={"from": "2026-10-04", "to": "2026-10-17"})
    result = calculate(record, ports)
    assert [p["start"] for p in result["periods"]] == ["2026-10-04"]
    [gap] = result["gaps"]
    assert (gap["start"], gap["kind"], gap["reason"]) == ("2026-10-11", "holiday", "s. 33 depends on the holiday pay")


def test_6_alberta_missing_week_start(ports):
    result = calculate(alberta([0, 12, 8, 8, 8, 8, 0], work_week_start=None), ports)
    assert (result["status"], result["reason_code"]) == ("REFUSED", "MISSING_PARAMETER:work_week_start")
