"""DESIGN 5.20 tests 9 (claimed against owed), 10 (pre-approval policy) and 12 (banked time)."""
from period_records import bc, ontario

from jurisengine.period import calculate

FACT_LINE = "Whether these hours were worked is a question of fact. This calculation takes the hours records as given."


def test_9_claimed_14(ports):
    claim = calculate(ontario(claimed_overtime_hours=14), ports)["claim"]
    assert (claim["claimed"], claim["required"], claim["difference"]) == (14, 9.5, 4.5)
    assert claim["fact_line"] == FACT_LINE
    assert claim["on_computed_periods_only"] is True
    assert [(d["start"], d["overtime"]) for d in claim["drivers"]] == [
        ("2026-10-11", 3.5), ("2026-10-25", 3), ("2026-10-18", 2), ("2026-10-04", 1)]


def test_9_claimed_5(ports):
    claim = calculate(ontario(claimed_overtime_hours=5), ports)["claim"]
    assert claim["difference"] == -4.5
    assert claim["fact_line"] == FACT_LINE


def test_10_ontario_policy_below_statute_and_approval_not_covered(ports):
    policy = {"pre_approval_required": True, "pays_overtime_hours": 2}
    result = calculate(ontario(policy=policy), ports)
    assert result["total_overtime_hours"]["total"] == 9.5
    assert "POLICY_BELOW_STATUTE" in result["policy"]["flags"]
    quoted = {q["citation"]: q["quote"] for q in result["policy"]["no_waiver"]}
    assert quoted["ESA 2000, s. 5(1)"].startswith("Subject to subsection (2), no employer")
    approval = result["policy"]["approval"]
    assert approval["status"] == "NOT_COVERED"
    assert approval["regulation"] == "O. Reg. 285/01"


def test_10_bc_approval_point_quotes_s35(bc_ports):
    policy = {"pre_approval_required": True, "pays_overtime_hours": 2}
    result = calculate(bc(policy=policy), bc_ports)
    assert "POLICY_BELOW_STATUTE" in result["policy"]["flags"]
    approval = result["policy"]["approval"]
    assert approval["status"] == "ANSWERED"
    assert approval["citation"] == "BC ESA, s. 35(1)"
    assert "requires, or directly or indirectly allows" in approval["quote"]
    assert "question of fact" in approval["fact_line"]


def test_10_policy_at_or_above_statute_not_flagged(ports):
    policy = {"pre_approval_required": False, "pays_overtime_hours": 9.5}
    result = calculate(ontario(policy=policy), ports)
    assert result["policy"]["flags"] == []


def test_12_ontario_banked_time_converted(ports):
    banked = calculate(ontario(banked_time_agreement=True), ports)["banked"]
    assert banked["time_off_hours"] == 14.25
    citations = [c["citation"] for c in banked["conditions"]]
    assert "ESA 2000, s. 22(7)" in citations
    assert "ESA 2000, s. 1(3)" in citations


def test_12_bc_banked_time_not_converted(bc_ports):
    banked = calculate(bc(banked_time_agreement=True), bc_ports)["banked"]
    assert banked["time_off_hours"] is None
    assert [c["citation"] for c in banked["conditions"]] == ["BC ESA, s. 42(1)", "BC ESA, s. 42(2)"]
    assert banked["note"]


def test_12_conditions_reported_without_agreement(ports):
    banked = calculate(ontario(), ports)["banked"]
    assert banked["time_off_hours"] is None
    assert "ESA 2000, s. 22(7)" in [c["citation"] for c in banked["conditions"]]
