"""DESIGN 5.20 after verifier pass 3: the Alberta overtime agreement and banked time taken, the
farm-or-ranch and collective-agreement inputs, and the added edge tests."""
from period_records import alberta, bc, canada, ontario, ontario_averaging

from jurisengine.period import calculate

AB_WEEK = [0, 12, 8, 8, 8, 8, 0]


def refused(result):
    return result["status"], result["reason_code"]


# 1. Alberta overtime agreement: no s. 22(1) rate line; s. 22(2), s. 23(2)(a) and (b) quoted
def test_alberta_agreement_has_no_rate_line(ports):
    result = calculate(alberta(AB_WEEK, banked_time_agreement=True), ports)
    [week] = result["periods"]
    assert week["overtime"]["total"] == 4
    assert "ab-esc-2000:s22(1)" not in week["section_ids"]
    assert "AB ESC, s. 22(1)" not in [q["citation"] for q in week["law"]]
    assert "AB ESC, s. 22(1)" not in result["quotes"]
    quoted = {q["citation"]: q["quote"] for q in result["banked"]["overtime_agreement"]}
    assert quoted["AB ESC, s. 22(2)"].startswith("Subsection (1) does not apply")
    assert quoted["AB ESC, s. 23(2)(a)"].startswith("time off with pay instead of overtime pay")
    assert "at least 1.5 times" in quoted["AB ESC, s. 23(2)(b)"]


def test_alberta_without_agreement_keeps_the_s22_1_rate(ports):
    [week] = calculate(alberta(AB_WEEK), ports)["periods"]
    assert "ab-esc-2000:s22(1)" in week["section_ids"]


# 2. Alberta note on banked time taken, quoting s. 1(1)(n)(ii)
def test_alberta_note_quotes_n_ii_and_asks_for_banked_time_taken(ports):
    result = calculate(alberta(AB_WEEK), ports)
    [note] = [n for n in result["notes"] if "(n)(ii)" in n]
    assert "time off with pay instead of overtime pay provided by an employer and taken by an employee" in note
    assert "must include" in note


# 3. Exclusions in the loaded Acts, with the exemption check
def test_alberta_farm_or_ranch_missing(ports):
    assert refused(calculate(alberta(AB_WEEK, farm_or_ranch=None), ports)) == (
        "REFUSED", "MISSING_PARAMETER:farm_or_ranch")


def test_alberta_farm_or_ranch_true_not_applicable(ports):
    result = calculate(alberta(AB_WEEK, farm_or_ranch=True), ports)
    assert refused(result) == ("REFUSED", "NOT_APPLICABLE")
    assert result["detail"]["citation"] == "AB ESC, s. 2.1(1)(b)"
    assert result["periods"] == []


def test_bc_collective_agreement_missing(ports):
    assert refused(calculate(bc(collective_agreement=None), ports)) == (
        "REFUSED", "MISSING_PARAMETER:collective_agreement")


def test_bc_collective_agreement_true_not_covered(ports):
    result = calculate(bc(collective_agreement=True), ports)
    assert refused(result) == ("REFUSED", "NOT_COVERED")
    assert result["detail"]["citation"] == "BC ESA, s. 3(2)"


def test_exclusion_runs_before_the_input_checks(ports):
    record = alberta(AB_WEEK, farm_or_ranch=True, work_week_start=None, general_holidays=None)
    assert refused(calculate(record, ports)) == ("REFUSED", "NOT_APPLICABLE")


# 4. Added tests
def test_weekly_totals_refused_for_canada_and_alberta(ports):
    totals = {"daily_hours": None, "weekly_totals": {"2026-10-04": 45}, "range": {"from": "2026-10-04", "to": "2026-10-10"}}
    assert refused(calculate(canada(**totals), ports)) == ("REFUSED", "MISSING_PARAMETER:daily_hours")
    assert refused(calculate(alberta([], **totals), ports)) == ("REFUSED", "MISSING_PARAMETER:daily_hours")


def test_range_end_outside_the_window_refuses(ports):
    record = ontario(range={"from": "2026-11-01", "to": "2026-11-14"}, daily_hours={})
    assert refused(calculate(record, ports)) == ("REFUSED", "OUTSIDE_CONSOLIDATION")


def test_canada_holiday_not_worked_is_still_a_gap(ports):
    record = canada()
    record["daily_hours"]["2026-10-12"] = 0
    result = calculate(record, ports)
    gap = next(g for g in result["gaps"] if g["start"] == "2026-10-11")
    assert gap["kind"] == "holiday"


def test_weekly_totals_not_on_a_week_start_refused(ports):
    record = ontario(daily_hours=None, weekly_totals={"2026-10-05": 45}, range={"from": "2026-10-04", "to": "2026-10-10"})
    assert refused(calculate(record, ports)) == ("REFUSED", "INVALID_INPUT:weekly_totals")


def test_weekly_totals_outside_the_range_refused(ports):
    record = ontario(daily_hours=None, weekly_totals={"2026-10-11": 45}, range={"from": "2026-10-04", "to": "2026-10-10"})
    assert refused(calculate(record, ports)) == ("REFUSED", "INVALID_INPUT:weekly_totals")


def test_averaging_under_two_weeks_refused(ports):
    assert refused(calculate(ontario_averaging(weeks=1), ports)) == ("REFUSED", "INVALID_INPUT:averaging")


def test_sunday_given_for_bc_or_canada_is_not_flagged(ports, bc_ports):
    assert calculate(bc(work_week_start="sunday"), bc_ports)["flags"] == []
    assert calculate(canada(work_week_start="sunday"), ports)["flags"] == []


# 5. Ontario averaging conditions also quote s. 22(3.1) and (3.2)
def test_ontario_averaging_quotes_s22_3_1_and_3_2(ports):
    quotes = calculate(ontario_averaging(), ports)["quotes"]
    assert quotes["ESA 2000, s. 22(3.1)"].startswith("If the employee is not represented by a trade union")
    assert quotes["ESA 2000, s. 22(3.2)"].startswith("If the employee is represented by a trade union")
