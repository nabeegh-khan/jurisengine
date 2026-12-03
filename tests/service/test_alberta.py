"""Alberta's Employment Standards Code is loaded (docs/CORPUS.md; DESIGN 3.1, 5.1): an Alberta
worker is answered from it, with its scope section named, and is no longer NOT_COVERED."""
from pathlib import Path

from jurisengine.service.cli import main

ROOT = Path(__file__).resolve().parents[2]
CORPUS, SEED = str(ROOT / "data" / "corpus"), str(ROOT / "data" / "seed")
QUESTION = "After how many hours in a work week does overtime pay start?"


# task JE_14nov_1700_A item 4: both limbs of s. 21 and the rate, pinned, so ranking (which differs
# between the adapters) can never quote one limb alone
AB_PINNED = ["  cite: AB ESC, s. 21(a) [ab-esc-2000:s21(a)]", "  cite: AB ESC, s. 21(b) [ab-esc-2000:s21(b)]",
             "  cite: AB ESC, s. 22(1) [ab-esc-2000:s22(1)]"]


def cites(out):
    return [line for line in out.splitlines() if line.startswith("  cite: ")]


def test_the_typed_alberta_46_hour_question_quotes_both_limbs_and_the_rate(capsys):
    question = "I work 46 hours a week. After how many hours in the week is overtime pay owed?"
    assert main(["ask", "--fixtures", CORPUS, "--seed", SEED, "--as-of", "2026-11-12", "--jurisdiction", "CA-AB",
                 question]) == 0
    out = capsys.readouterr().out
    assert cites(out) == AB_PINNED
    assert "in excess of 8 on each work day" in out and "in excess of 44 hours in the work week, whichever is greater" in out


def run_ask(capsys, *who):
    assert main(["ask", "--fixtures", CORPUS, "--seed", SEED, "--as-of", "2026-11-12", *who, QUESTION]) == 0
    return capsys.readouterr().out


def test_an_alberta_worker_is_answered_from_the_code_with_its_scope_section(capsys):
    out = run_ask(capsys, "--person", "p-abw", "--employer", "e-abw")
    assert out.splitlines()[0] == "status: answer  jurisdiction: CA-AB  reason: -"
    assert "considered=['place_of_work_ab']" in out
    assert cites(out) == AB_PINNED
    assert "  scope: AB ESC, s. 2(1) <" in out


def test_an_alberta_override_is_no_longer_not_covered(capsys):
    out = run_ask(capsys, "--jurisdiction", "CA-AB")
    assert out.splitlines()[0] == "status: answer  jurisdiction: CA-AB  reason: -"


def test_the_quoted_overtime_rule_is_in_the_answer(capsys):
    out = run_ask(capsys, "--jurisdiction", "CA-AB")
    assert "in excess of 44 hours in the work week" in out
    assert "at least 1.5 times the employee’s wage rate" in out


def test_an_alberta_daily_hours_question_pins_the_daily_rule_with_the_caveat(capsys):
    assert main(["ask", "--fixtures", CORPUS, "--seed", SEED, "--as-of", "2026-11-12", "--jurisdiction", "CA-AB",
                 "I worked 10 hours a day for 5 days, 50 hours this week. How much overtime am I owed?"]) == 0
    out = capsys.readouterr().out
    assert out.splitlines()[0] == "status: answer  jurisdiction: CA-AB  reason: -"
    assert "topic: topic=overtime_daily cell_status=confirmed" in out
    assert cites(out) == AB_PINNED
    assert "AR 14/97" in out
