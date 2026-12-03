"""A stated manager or supervisor exemption refuses NOT_APPLICABLE (DESIGN 5.7, BUILD.md 17:35 beat 2)."""
from pathlib import Path

import pytest

from jurisengine.service.cli import main
from jurisengine.service.exemptions import stated_exemption
from jurisengine.service.locale import load_locale

ROOT = Path(__file__).resolve().parents[2]
BEAT_2 = "I am a supervisor in Ontario. Am I owed overtime after 44 hours?"


def ask_cli(capsys, jurisdiction, question):
    main(["ask", "--fixtures", str(ROOT / "data" / "corpus"), "--seed", str(ROOT / "data" / "seed"),
          "--as-of", "2026-11-12", "--jurisdiction", jurisdiction, question])
    return capsys.readouterr().out


@pytest.mark.parametrize("question", [
    "I am a supervisor in Ontario. Am I owed overtime after 44 hours?",  # beat 2
    "I'm a shift supervisor. Am I owed overtime?",
    "Im a manager. Do I get overtime pay?",
    "I am currently a manager. Am I owed overtime after 44 hours?",
    "I work as an assistant manager. Do I get overtime?",
    "I AM A MANAGER. AM I OWED OVERTIME?",
    "I am a supervisor in Ontario. Am I entitled to overtime?",
])
def test_an_opening_statement_of_the_askers_own_role_refuses(question):
    assert stated_exemption(question, "overtime_weekly", "CA-ON") is not None


@pytest.mark.parametrize("question", [
    # someone else's words or role (passes 1-3)
    "My supervisor makes me work 50 hours a week. How much overtime am I owed?",
    "My manager says I am not owed overtime after 44 hours. Am I?",
    "As my manager told me, I am not owed overtime after 44 hours. Is that right?",
    "My employer classifies me as a manager but I just stock shelves. Am I owed overtime?",
    "My employer says I'm a supervisor but I'm not. Am I owed overtime?",
    "My boss says I am a manager. Do I get overtime?",
    "I was told I am a manager. Am I owed overtime?",
    "I wonder if I am a manager. Am I owed overtime?",
    "As a supervisor told me, I am not owed overtime. Is that right?",
    "As the manager explained, I get no overtime. Am I owed overtime?",
    "As your supervisor, can I deny overtime?",
    # negations, possessives, comparisons
    "I am not managerial. Am I owed overtime?", "I am no manager. Am I owed overtime?",
    "I'm a manager's assistant. Am I owed overtime?", "I am paid the same as a manager. Am I owed overtime?",
    # past or future roles
    "I am a former manager, now a cashier. Am I owed overtime?",
    "I am a retired manager working part time. Am I owed overtime?",
    "I'm an aspiring manager. Am I owed overtime?",
    # an HR or payroll manager asking about an employee
    "I am a payroll manager. Is an employee who worked 46 hours owed overtime?",
    "I am an HR manager. Are my staff owed overtime after 44 hours?",
    # no question about the asker's own overtime
    "I am a supervisor. What does the Act say about overtime?",
    # delta check: the role word inside a longer title, or used as an adjective
    "I am a managerial assistant. Am I owed overtime?", "I am a supervisory clerk. Am I owed overtime?",
    "I am a manager-in-training. Am I owed overtime?", "I am a manager trainee. Am I owed overtime?",
    # delta check: a manager asking about other workers
    "I am a manager. Do I have to pay my cashiers overtime?",
    "I am a supervisor. Do I have to give my servers overtime pay?",
    "I work as a manager. Do I owe my crew overtime?",
    # delta check: the title does not match the work
    "I am a manager in title only. Am I owed overtime?",
    "I am a store manager but I mostly stock shelves. Am I owed overtime?",
    "I am a project manager acting as a developer. Am I owed overtime?",
    # second delta check: a comma, "and" or a further sentence undercuts the title
    "I am a store manager, but I mostly stock shelves. Am I owed overtime?",
    "I am a manager, in title only. Am I owed overtime?",
    "I am a manager, but I don't supervise anyone. Am I owed overtime?",
    "I am a manager and I mostly stock shelves. Am I owed overtime?",
    "I am a manager and a cashier. Am I owed overtime?",
    "I am a manager, not really, I'm a cashier. Am I owed overtime?",
    "I'm a manager, at least that's my title. Am I owed overtime?",
    "Im a manager, kind of. Am I owed overtime?",
    "I am a supervisor in BC, no one reports to me. Am I entitled to overtime?",
    "I am a manager; I was demoted last week. Am I owed overtime for last month?",
    "I am a manager. I mostly stock shelves. Am I owed overtime?",
    "I am a manager. Am I owed overtime even though I don't supervise anyone?",
    "I am a manager. Am I owed overtime if it is a title only?",
    # third delta check: the second sentence is open-ended, so only an allow-listed question refuses
    "I am a manager. Do I get to approve overtime for the cashiers?",
    "I am a manager. Do I get to give my crew overtime?",
    "I am a manager. Am I eligible to claim overtime for the dishwashers?",
    "I am a manager. Do I get overtime when I do the same work as the cashiers?",
    "I am a manager. Do I get overtime for stocking shelves most of the day?",
    "I am a manager. Do I get overtime while I am still in training?",
    "I am a manager. Do I get overtime at my second job?",
    "I am a manager. Am I owed overtime for the hours I worked before my promotion?",
    "I am a manager. Am I owed overtime from my previous employer?",
    # stated misses (DESIGN 5.7): answered with the caveat although the asker may be exempt
    "I am a manager and I worked 50 hours this week. How much overtime am I owed?",
    "As a manager, am I owed overtime?",
    "my supervisors said overtime", "management told me", "SUPERVISORY role",
])
def test_anything_else_is_not_a_stated_exemption(question):
    # the safe direction: answered, with the regulation caveat (DESIGN 5.7)
    assert stated_exemption(question, "overtime_weekly", "CA-ON") is None


def test_superintendent_counts_only_under_the_canada_labour_code():
    q = "I am a superintendent. Am I owed overtime?"
    assert stated_exemption(q, "overtime_weekly", "CA") is not None
    assert stated_exemption(q, "overtime_weekly", "CA-BC") is None
    assert stated_exemption(q, "overtime_weekly", "CA-ON") is None


def test_a_bc_supervisor_fits_the_regulations_manager_definition():
    # B.C. Reg. 396/95 s. 1: "manager" means a person whose principal employment responsibilities
    # consist of supervising or directing human or other resources
    assert stated_exemption("I am a supervisor. Am I owed overtime?", "overtime_weekly", "CA-BC") is not None


def test_beat_2_is_refused_not_applicable_naming_the_regulation(capsys):
    out = ask_cli(capsys, "CA-ON", BEAT_2)
    assert "status: refusal" in out and "reason: NOT_APPLICABLE" in out
    assert "exemption: O. Reg. 285/01, s. 8(b)" in out
    assert load_locale("en")["exemption.overtime_weekly.CA-ON"] in out


def test_a_daily_overtime_question_from_a_manager_is_caught_through_the_weekly_cell(capsys):
    out = ask_cli(capsys, "CA-ON", "I am a manager. Am I owed daily overtime after working 10 hours a day?")
    assert "reason: NOT_APPLICABLE" in out and "O. Reg. 285/01, s. 8(b)" in out


@pytest.mark.parametrize("jurisdiction,ref", [("CA-BC", "B.C. Reg. 396/95, s. 34(f)"),
                                              ("CA", "Canada Labour Code, s. 167(2)(a)")])
def test_bc_and_federal_managers_are_refused_with_their_own_provision(capsys, jurisdiction, ref):
    out = ask_cli(capsys, jurisdiction, "I am a manager. Am I owed overtime after 40 hours in a week?")
    assert "reason: NOT_APPLICABLE" in out and f"exemption: {ref}" in out


def test_a_worker_who_states_no_role_is_still_answered_with_the_caveat(capsys):
    out = ask_cli(capsys, "CA-ON", "Am I owed overtime after 44 hours in a week?")
    assert "status: answer" in out and "caveat: " in out


def test_a_manager_asking_about_vacation_is_not_refused_on_this_ground(capsys):
    out = ask_cli(capsys, "CA-ON", "I am a manager. How many weeks of vacation do I get after one year?")
    assert "NOT_APPLICABLE" not in out


@pytest.mark.parametrize("place,jurisdiction,refused", [
    ("Ontario", "CA-ON", True), ("Quebec", "CA-ON", False), ("Canada", "CA-ON", False),
    ("B.C.", "CA-BC", True), ("British Columbia", "CA-BC", True), ("Ontario", "CA-BC", False),
    ("Canada", "CA", True), ("Ontario", "CA", False),
])
def test_a_stated_place_must_be_the_jurisdiction_answered(place, jurisdiction, refused):
    # delta check 4: "I am a manager in Quebec." under CA-ON was refused with the Ontario text
    q = f"I am a manager in {place.rstrip('.')}. Am I owed overtime after 44 hours?"
    assert (stated_exemption(q, "overtime_weekly", jurisdiction) is not None) is refused
