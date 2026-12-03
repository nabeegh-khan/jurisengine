"""DESIGN 5.20 test 15 (the eval file) and the demo command on test 1's record."""
import json
import subprocess
import sys

import pytest
from period_ports import ROOT
from period_records import ontario

from jurisengine.period import calculate

EVAL = ROOT / "data" / "period" / "eval.json"
DEMO = ROOT / "data" / "period" / "priya_october.json"
CASES = json.loads(EVAL.read_text(encoding="utf-8"))["cases"]


def test_15_eval_holds_ten_cases_without_a_jurisdiction_field():
    assert [c["spec_case"] for c in CASES] == ["1", "2", "3", "5", "6", "7", "8", "9", "10", "11"]
    for case in CASES:
        assert "jurisdiction" not in case["record"]
        worker = case["record"]["worker"]
        assert (worker["person_id"] and worker["employer_id"]) or case["record"]["facts"]


@pytest.mark.parametrize("case", CASES, ids=[c["id"] for c in CASES])
def test_15_eval_case(case, ports):
    result = calculate(case["record"], ports)
    expected = case["expected"]
    assert result["status"] == expected["status"]
    assert result["reason_code"] == expected["reason_code"]
    total = result["total_overtime_hours"]["total"] if result["total_overtime_hours"] else None
    assert total == expected["total"]
    if "claim_difference" in expected:
        assert result["claim"]["difference"] == expected["claim_difference"]
    if "policy_flags" in expected:
        assert result["policy"]["flags"] == expected["policy_flags"]


def test_demo_record_is_test_1():
    assert json.loads(DEMO.read_text(encoding="utf-8")) == ontario()


def test_cli_prints_the_demo_lines():
    run = subprocess.run([sys.executable, "-m", "jurisengine.period", str(DEMO)],
                         capture_output=True, text=True, encoding="utf-8", cwd=ROOT, check=True)
    out = run.stdout
    for line in ("2026-10-04 to 2026-10-10", "2026-10-11 to 2026-10-17",
                 "2026-10-18 to 2026-10-24", "2026-10-25 to 2026-10-31"):
        assert any(line in row and "ESA 2000, s. 22(1)" in row for row in out.splitlines()), line
    assert "Total overtime required: 9.5 hours" in out
    assert "2026-09-27 to 2026-10-03" in out and "partial week" in out
    assert "Claimed: 14 hours" in out
    assert "Difference: +4.5 hours" in out


def test_cli_json_flag():
    run = subprocess.run([sys.executable, "-m", "jurisengine.period", str(DEMO), "--json"],
                         capture_output=True, text=True, encoding="utf-8", cwd=ROOT, check=True)
    assert json.loads(run.stdout)["total_overtime_hours"]["total"] == 9.5


def test_cli_bad_path_exits_2(tmp_path):
    run = subprocess.run([sys.executable, "-m", "jurisengine.period", str(tmp_path / "none.json")],
                         check=False, capture_output=True, text=True, encoding="utf-8", cwd=ROOT)
    assert run.returncode == 2
    assert run.stderr.startswith("error:")
