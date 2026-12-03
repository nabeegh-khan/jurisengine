"""DESIGN 5.20 test 8: averaging (Ontario computed; BC, Canada and Alberta refused)."""
from period_records import alberta, bc, canada, ontario_averaging

from jurisengine.period import calculate


def test_8_ontario_two_week_averaging(ports):
    result = calculate(ontario_averaging(), ports)
    assert result["status"] == "PARTIAL"
    periods = {(p["start"], p["end"]): p for p in result["periods"]}
    first = periods[("2026-10-04", "2026-10-17")]
    second = periods[("2026-10-18", "2026-10-31")]
    assert first["kind"] == second["kind"] == "averaging_period"
    assert (first["hours_worked"], first["figures"]["threshold"], first["overtime"]["total"]) == (88, 88, 0)
    assert (second["hours_worked"], second["figures"]["threshold"], second["overtime"]["total"]) == (92, 88, 4)
    assert result["total_overtime_hours"]["total"] == 4
    assert [(g["start"], g["end"], g["kind"]) for g in result["gaps"]] == [
        ("2026-09-27", "2026-10-03", "partial_week")]  # a standard week before first_period_starts
    assert "on-esa-2000:s22(2)" in first["section_ids"]


def test_8_without_averaging_the_first_fortnight_owes_6(ports):
    result = calculate(ontario_averaging(averaging=None), ports)
    weeks = {p["start"]: p["overtime"]["total"] for p in result["periods"]}
    assert weeks["2026-10-04"] + weeks["2026-10-11"] == 6


def test_8_agreement_is_an_assumption_with_conditions_quoted(ports):
    result = calculate(ontario_averaging(), ports)
    assert any("assum" in note for note in result["notes"])
    assert {"ESA 2000, s. 22(2)", "ESA 2000, s. 22(3)", "ESA 2000, s. 1(3)"} <= set(result["quotes"])


def test_8_period_over_the_limit(ports):
    result = calculate(ontario_averaging(weeks=6), ports)
    assert (result["status"], result["reason_code"]) == ("REFUSED", "AVERAGING_PERIOD_OVER_LIMIT")
    assert result["detail"]["citation"] == "ESA 2000, s. 22(2)(b)"


def test_8_bc_averaging_needs_the_schedule(ports):
    result = calculate(bc(averaging={"weeks": 2, "first_period_starts": "2026-10-04"}), ports)
    assert (result["status"], result["reason_code"]) == ("REFUSED", "MISSING_PARAMETER:scheduled_hours")
    assert result["detail"]["citation"] == "BC ESA, s. 37(6)"


def test_8_canada_averaging_not_covered(ports):
    result = calculate(canada(averaging={"weeks": 2, "first_period_starts": "2026-10-04"}), ports)
    assert (result["status"], result["reason_code"]) == ("REFUSED", "NOT_COVERED")
    assert result["detail"]["citation"] == "CLC, s. 169(2)"


def test_8_alberta_averaging_not_covered(ports):
    record = alberta([0, 12, 8, 8, 8, 8, 0], averaging={"weeks": 2, "first_period_starts": "2026-10-04"})
    result = calculate(record, ports)
    assert (result["status"], result["reason_code"]) == ("REFUSED", "NOT_COVERED")
    assert result["detail"]["citation"] == "AB ESC, s. 1(1)"


def test_window_is_checked_before_the_averaging_limits_are_read(ports):
    record = ontario_averaging(range={"from": "2025-10-01", "to": "2025-10-31"})
    result = calculate(record, ports)
    assert (result["status"], result["reason_code"]) == ("REFUSED", "OUTSIDE_CONSOLIDATION")
