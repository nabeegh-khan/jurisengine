"""DESIGN 5.20 after verifier pass 2: CLC ss. 170 and 175, BC s. 36, which hours count,
NO_PERIOD_COMPUTED and the averaging limit edge."""
from period_records import alberta, bc, canada, ontario, ontario_averaging

from jurisengine.period import calculate


def test_canada_modified_work_schedule_missing(ports):
    result = calculate(canada(modified_work_schedule=None), ports)
    assert (result["status"], result["reason_code"]) == ("REFUSED", "MISSING_PARAMETER:modified_work_schedule")


def test_canada_modified_work_schedule_true_needs_the_schedule(ports):
    result = calculate(canada(modified_work_schedule=True), ports)
    assert (result["status"], result["reason_code"]) == ("REFUSED", "MISSING_PARAMETER:schedule")
    assert result["detail"]["citation"] == "CLC, s. 170"
    assert result["detail"]["quote"].startswith("Subject to subsection (3), an employer may")


def test_canada_review_names_ss_167_2_b_and_175(ports):
    result = calculate(canada(), ports)
    assert result["exemption"]["regulation"] == "regulations under CLC, ss. 167(2)(b) and 175"
    assert "ss. 167(2)(b) and 175" in result["exemption"]["line"]
    assert any("167(2)(b)" in n and "175" in n for n in result["notes"])


def test_canada_old_review_name_not_accepted(ports):
    record = canada()
    record["exemption_review"]["instrument"] = "regulations under CLC, s. 167(2)(b)"
    assert calculate(record, ports)["reason_code"] == "NOT_COVERED:exemption_check"


def test_canada_standard_hours_note_cites_the_full_s166_definition(ports):
    result = calculate(canada(), ports)
    definition = ("standard hours of work means the hours of work established pursuant to section 169 or 170 "
                  "or in any regulations made pursuant to section 175")
    assert definition in result["quotes"]["CLC, s. 166"]
    assert any("section 169 or 170" in n for n in result["notes"])


def test_bc_note_quotes_s36_1(bc_ports):
    result = calculate(bc(), bc_ports)
    [note] = [n for n in result["notes"] if "s. 36" in n]
    assert "outside" in note
    assert "at least 32 consecutive hours free from work each week" in note
    assert "BC ESA, s. 36(1)" in result["quotes"]


def test_hours_note_names_the_work_provisions_bc(bc_ports):
    result = calculate(bc(), bc_ports)
    note = next(n for n in result["notes"] if n.startswith("Hours are"))
    for label in ("BC ESA, s. 1(2)", "BC ESA, s. 32(2)", "BC ESA, s. 1(1)"):
        assert label in note
    assert result["quotes"]["BC ESA, s. 1(2)"].startswith("An employee is deemed to be at work while on call")
    assert result["quotes"]["BC ESA, s. 32(2)"].startswith("An employer who requires an employee to work")
    assert '"day" means' in result["quotes"]["BC ESA, s. 1(1)"]


def test_hours_note_names_the_work_provisions_canada(ports):
    result = calculate(canada(), ports)
    note = next(n for n in result["notes"] if n.startswith("Hours are"))
    assert "CLC, s. 169.1(1)" in note and "CLC, s. 166" in note
    assert "at their disposal" in result["quotes"]["CLC, s. 169.1(1)"]
    assert "day means any period of twenty-four consecutive hours" in result["quotes"]["CLC, s. 166"]


def test_hours_note_names_the_work_day_alberta(ports):
    result = calculate(alberta([0, 12, 8, 8, 8, 8, 0]), ports)
    note = next(n for n in result["notes"] if n.startswith("Hours are"))
    assert "AB ESC, s. 1(1)" in note and "work day" in note
    assert "“work day” means a 24-hour period" in result["quotes"]["AB ESC, s. 1(1)"]


def test_empty_daily_hours_refuses_no_period_computed(ports):
    result = calculate(ontario(daily_hours={}), ports)
    assert (result["status"], result["reason_code"]) == ("REFUSED", "NO_PERIOD_COMPUTED")
    assert {g["kind"] for g in result["gaps"]} == {"partial_week", "missing_days"}


def test_ontario_averaging_four_weeks_computed(ports):
    record = ontario_averaging(weeks=4, range={"from": "2026-10-04", "to": "2026-10-31"})
    result = calculate(record, ports)
    assert result["status"] == "COMPUTED"
    [period] = result["periods"]
    # 50 + 38 + 46 + 46 = 180 against 4 x 44 = 176 (test 8's weeks)
    assert (period["hours_worked"], period["figures"]["threshold"], period["overtime"]["total"]) == (180, 176, 4)


def test_ontario_averaging_five_weeks_over_the_limit(ports):
    result = calculate(ontario_averaging(weeks=5), ports)
    assert (result["status"], result["reason_code"]) == ("REFUSED", "AVERAGING_PERIOD_OVER_LIMIT")


def test_a_cut_averaging_period_is_a_partial_period_gap(ports):
    record = ontario_averaging(range={"from": "2026-10-04", "to": "2026-10-24"})
    result = calculate(record, ports)
    gap = next(g for g in result["gaps"] if g["start"] == "2026-10-18")
    assert gap["kind"] == "partial_period"
    assert gap["reason"] == "needs the full averaging period's hours"
