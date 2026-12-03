"""DESIGN 5.20 after verifier pass 1: holidays in all four jurisdictions, test 1b, test 4's third
week and item 16."""
import json
import subprocess
import sys

import pytest
from period_ports import ROOT
from period_records import (
    alberta,
    bc,
    canada,
    days,
    ontario,
    ontario_1b,
    ontario_averaging,
)

import jurisengine.period.report as report_module
from jurisengine.period import calculate
from jurisengine.period.inputs import loads


def gap_at(result, start):
    return next(g for g in result["gaps"] if g["start"] == start)


def test_1b_ontario_thanksgiving_worked_is_a_gap_citing_s31(ports):
    result = calculate(ontario_1b(), ports)
    gap = gap_at(result, "2026-10-11")
    assert (gap["kind"], gap["citation"]) == ("holiday", "ESA 2000, s. 31")
    assert gap["reason"] == "s. 31 depends on the holiday pay"
    assert result["total_overtime_hours"]["total"] == 6
    assert result["quotes"]["ESA 2000, s. 31"].startswith("If an employee receives premium pay")


def test_bc_holiday_worked_is_a_gap_citing_s46_with_a_note(bc_ports):
    record = bc()
    record["daily_hours"]["2026-10-12"] = 8
    result = calculate(record, bc_ports)
    gap = gap_at(result, "2026-10-11")
    assert (gap["kind"], gap["citation"], gap["reason"]) == (
        "holiday", "BC ESA, s. 46", "s. 46 depends on the holiday pay")
    assert any("s. 46" in note and "outside" in note for note in result["notes"])
    assert "BC ESA, s. 46" in result["quotes"]


@pytest.mark.parametrize("make", [ontario, bc, canada, lambda **kw: alberta([0, 12, 8, 8, 8, 8, 0], **kw)])
def test_general_holidays_required_in_all_four(make, ports, bc_ports):
    result = calculate(make(general_holidays=None), bc_ports)
    assert (result["status"], result["reason_code"]) == ("REFUSED", "MISSING_PARAMETER:general_holidays")


def test_holiday_listed_but_not_worked_is_computed_in_ontario(ports):
    result = calculate(ontario(), ports)
    assert "2026-10-11" in [p["start"] for p in result["periods"]]


def test_4_alberta_weekly_branch(ports):
    result = calculate(alberta([0, 8, 8, 8, 8, 8, 8]), ports)
    [week] = result["periods"]
    assert (week["figures"]["daily"], week["figures"]["weekly"], week["overtime"]["total"]) == (0, 4, 4)


def test_16_exemption_runs_first(ports):
    record = ontario(role="manager", work_week_start=None, daily_hours=None, weekly_totals={"2026-10-04": 45})
    result = calculate(record, ports)
    assert (result["status"], result["reason_code"]) == ("REFUSED", "NOT_APPLICABLE")


def test_16_canada_banked_time_converted(ports):
    banked = calculate(canada(banked_time_agreement=True), ports)["banked"]
    assert banked["time_off_hours"] == 31.5
    assert "CLC, s. 174(1)(b)" in [c["citation"] for c in banked["conditions"]]


def test_16_alberta_banked_time_not_converted(ports):
    banked = calculate(alberta([0, 12, 8, 8, 8, 8, 0], banked_time_agreement=True), ports)["banked"]
    assert banked["time_off_hours"] is None
    assert [c["citation"] for c in banked["conditions"]] == ["AB ESC, s. 23(1)", "AB ESC, s. 23(2)"]


def test_16_canada_approval_quotes_s174_1(ports):
    approval = calculate(canada(policy={"pre_approval_required": True, "pays_overtime_hours": None}),
                         ports)["policy"]["approval"]
    assert (approval["status"], approval["citation"]) == ("ANSWERED", "CLC, s. 174(1)")
    assert "required or permitted to work overtime" in approval["quote"]


def test_16_alberta_approval_quotes_s1_1(ports):
    record = alberta([0, 12, 8, 8, 8, 8, 0], policy={"pre_approval_required": True, "pays_overtime_hours": None})
    approval = calculate(record, ports)["policy"]["approval"]
    assert (approval["status"], approval["citation"]) == ("ANSWERED", "AB ESC, s. 1(1)")
    assert approval["quote"].startswith("“hours of work” means")


def test_16_date_repeated_in_another_spelling(ports):
    record = ontario()
    record["daily_hours"]["20261005"] = 9
    result = calculate(record, ports)
    assert (result["status"], result["reason_code"]) == ("REFUSED", "INVALID_INPUT:daily_hours")


def test_16_json_key_given_twice(ports):
    text = '{"daily_hours": {"2026-10-05": 9, "2026-10-05": 0}}'
    record = {**ontario(), "daily_hours": loads(text)["daily_hours"]}
    result = calculate(record, ports)
    assert (result["status"], result["reason_code"]) == ("REFUSED", "INVALID_INPUT:daily_hours")


def test_16_json_key_given_twice_through_the_cli(tmp_path):
    body = json.dumps(ontario()).replace('"2026-10-05": 9', '"2026-10-05": 9, "2026-10-05": 0')
    path = tmp_path / "dup.json"
    path.write_text(body, encoding="utf-8")
    run = subprocess.run([sys.executable, "-m", "jurisengine.period", str(path), "--json"],
                         capture_output=True, text=True, encoding="utf-8", cwd=ROOT, check=True)
    assert json.loads(run.stdout)["reason_code"] == "INVALID_INPUT:daily_hours"


def test_16_date_outside_the_range(ports):
    record = ontario()
    record["daily_hours"]["2026-11-01"] = 0
    result = calculate(record, ports)
    assert (result["status"], result["reason_code"]) == ("REFUSED", "INVALID_INPUT:daily_hours")


def test_16_weeks_before_the_averaging_start_are_standard_weeks(ports):
    record = ontario_averaging(range={"from": "2026-10-04", "to": "2026-10-31"},
                               averaging={"weeks": 2, "first_period_starts": "2026-10-18"})
    result = calculate(record, ports)
    kinds = {(p["start"], p["end"]): p["kind"] for p in result["periods"]}
    assert kinds == {("2026-10-04", "2026-10-10"): "week", ("2026-10-11", "2026-10-17"): "week",
                     ("2026-10-18", "2026-10-31"): "averaging_period"}
    weeks = {p["start"]: p["overtime"]["total"] for p in result["periods"]}
    assert weeks["2026-10-04"] + weeks["2026-10-11"] == 6  # "6 without averaging" (test 8)
    assert weeks["2026-10-18"] == 4
    assert result["gaps"] == []


def test_16_the_report_path_grounds_every_stated_rule(ports, monkeypatch):
    seen = []

    def spy(statements):
        seen.extend(statements)
        raise report_module.Refusal("UNGROUNDED_NUMBER", {"spy": True})

    monkeypatch.setattr(report_module, "ground", spy)
    result = calculate(ontario(), ports)
    assert result["reason_code"] == "UNGROUNDED_NUMBER"
    assert ("in excess of 44 hours in each work week", "ESA 2000, s. 22(1)") in [(s, c) for s, c, _ in seen]


def test_16_holiday_listed_with_a_day_missing_is_a_missing_day_gap(ports):
    record = alberta([], daily_hours=days("2026-10-04", [0, 12, 8, 8, 8, 8]), general_holidays=["2026-10-05"])
    result = calculate(record, ports)
    assert result["reason_code"] == "NO_PERIOD_COMPUTED"
    assert result["gaps"][0]["kind"] == "missing_days"
