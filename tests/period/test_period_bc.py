"""DESIGN 5.20 tests 2, 6 (BC) and 7 (BC). The figures run on `bc_ports` (conftest: the BC
fixture's window moved to 1 September, texts unchanged); on the real corpus an October BC
range is outside the consolidation window and refuses (DESIGN 5.8)."""
from period_records import bc

from jurisengine.period import calculate


def by_week(result):
    return {(p["start"], p["end"]): p["overtime"]["by_rate"] for p in result["periods"]}


def test_october_bc_range_is_outside_the_real_consolidation_window(ports):
    result = calculate(bc(), ports)
    assert (result["status"], result["reason_code"]) == ("REFUSED", "OUTSIDE_CONSOLIDATION")


def test_2_bc_month(bc_ports):
    result = calculate(bc(), bc_ports)
    assert result["status"] == "PARTIAL"
    assert result["jurisdiction"] == "CA-BC"
    weeks = by_week(result)
    assert weeks[("2026-10-04", "2026-10-10")] == {"1.5": 10, "2": 0}
    assert weeks[("2026-10-11", "2026-10-17")] == {"1.5": 12, "2": 1}
    assert weeks[("2026-10-18", "2026-10-24")] == {"1.5": 0, "2": 0}
    assert weeks[("2026-10-25", "2026-10-31")] == {"1.5": 8, "2": 0}
    assert result["total_overtime_hours"]["by_rate"] == {"1.5": 30, "2": 1}
    assert [(g["start"], g["end"], g["kind"]) for g in result["gaps"]] == [
        ("2026-09-27", "2026-10-03", "partial_week")]


def test_2_bc_week_11_to_17_figures(bc_ports):
    result = calculate(bc(), bc_ports)
    week = next(p for p in result["periods"] if p["start"] == "2026-10-11")
    assert week["hours_worked"] == 53
    assert week["figures"]["daily"] == {"1.5": 4, "2": 1}
    assert week["figures"]["weekly_counted"] == 48
    assert week["figures"]["weekly"] == 8
    assert {"bc-esa-1996:s40(1)", "bc-esa-1996:s40(2)", "bc-esa-1996:s40(3)"} <= set(week["section_ids"])


def test_6_bc_week_start_given_as_monday_is_flagged_not_used(bc_ports):
    result = calculate(bc(work_week_start="monday"), bc_ports)
    assert result["status"] == "PARTIAL"
    assert result["total_overtime_hours"]["by_rate"] == {"1.5": 30, "2": 1}
    [flag] = [f for f in result["flags"] if f["code"] == "WEEK_START_FIXED_BY_STATUTE"]
    assert flag["citation"] == "BC ESA, s. 1(1)"


def test_7_weekly_totals_alone_refused_in_bc(ports):
    record = bc(daily_hours=None, weekly_totals={"2026-10-04": 45},
                range={"from": "2026-10-04", "to": "2026-10-10"})
    result = calculate(record, ports)
    assert (result["status"], result["reason_code"]) == ("REFUSED", "MISSING_PARAMETER:daily_hours")
