"""New Brunswick's Employment Standards Act is loaded (docs/CORPUS.md; docs/DECISIONS.md, 17 Nov 2026;
DESIGN 3.1, 5.1, 5.6, 5.7): a New Brunswick worker is answered from it, with its scope section named,
and is no longer NOT_COVERED. Each cell's sections were read from the Act on 17 Nov 2026."""
import csv
from datetime import date
from pathlib import Path

import pytest

from jurisengine.service.cli import main
from jurisengine.service.locale import load_locale
from jurisengine.service.memory_ports import MemoryPorts
from jurisengine.service.pipeline import Request, answer

ROOT = Path(__file__).resolve().parents[2]
CORPUS, SEED = str(ROOT / "data" / "corpus"), str(ROOT / "data" / "seed")
AS_OF = date(2026, 11, 12)
WORKER = ("p-nbw", "e-nbw")
OVERTIME = "After how many hours in a work week does overtime pay start?"
CELLS = {  # (topic) -> (status, sections), as recorded in docs/DECISIONS.md, 17 Nov 2026
    "overtime_weekly": ("confirmed", ["nb-esa-1982:s15(1)", "nb-esa-1982:s16", "nb-esa-1982:s9(1)(c)",
                                     "nb-esa-1982:s9(1)(d)"]),
    "public_holidays": ("confirmed", ["nb-esa-1982:s18(2)", "nb-esa-1982:s19(1)"]),
    "vacation": ("confirmed", ["nb-esa-1982:s24(1)", "nb-esa-1982:s24(1.1)", "nb-esa-1982:s25(1)"]),
    "termination_notice": ("confirmed", ["nb-esa-1982:s30(1)", "nb-esa-1982:s34(1)"]),
    "severance_pay": ("not_applicable", []),
}
QUESTIONS = {
    "public_holidays": "Am I paid for a public holiday?",
    "vacation": "How many weeks of vacation do I get?",
    "termination_notice": "How much notice must my employer give me if I am terminated?",
    "severance_pay": "I was let go after 8 years. How much severance am I entitled to?",
}


def read(name):
    with (ROOT / "data" / "seed" / f"{name}.csv").open(encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


@pytest.fixture(scope="module")
def ports():
    return MemoryPorts.from_files(sorted((ROOT / "data" / "corpus").glob("*.txt")), ROOT / "data" / "seed", "en")


def run_ask(capsys, *who, question=OVERTIME):
    assert main(["ask", "--fixtures", CORPUS, "--seed", SEED, "--as-of", "2026-11-12", *who, question]) == 0
    return capsys.readouterr().out


@pytest.mark.parametrize("topic", sorted(CELLS))
def test_the_new_brunswick_cell_has_its_status_and_sections(topic):
    status, sections = CELLS[topic]
    assert [r["status"] for r in read("topic_cell") if (r["topic"], r["jurisdiction"]) == (topic, "CA-NB")] == [status]
    assert sorted(r["section_id"] for r in read("topic_cell_section")
                  if (r["topic"], r["jurisdiction"]) == (topic, "CA-NB")) == sections


def test_no_cell_is_claimed_where_the_act_leaves_the_rule_to_a_regulation():
    cells = {r["topic"] for r in read("topic_cell") if r["jurisdiction"] == "CA-NB"}
    assert not cells & {"overtime_daily", "overtime_averaging"}


def test_a_new_brunswick_worker_is_answered_from_the_act_with_its_scope_section(capsys):
    out = run_ask(capsys, "--person", *_flags(WORKER))
    assert out.splitlines()[0] == "status: answer  jurisdiction: CA-NB  reason: -"
    assert "considered=['place_of_work_nb']" in out
    assert "  cite: NB ESA, s. 16 [nb-esa-1982:s16]" in out
    assert "  cite: NB ESA, s. 15(1) [nb-esa-1982:s15(1)]" in out
    assert "  scope: NB ESA, s. 2 <" in out


def test_the_overtime_answer_quotes_the_rate_and_the_caveat_names_the_regulation(ports):
    out = answer(Request(OVERTIME, *WORKER, None, AS_OF), ports, load_locale("en"))
    assert (out.status, out.jurisdiction) == ("answer", "CA-NB")
    assert "one and one-half times the minimum wage rate" in out.text
    assert out.caveats == [load_locale("en")["caveat.overtime_weekly.CA-NB"]]
    assert "2022-15" in out.caveats[0] and "2022-15" not in out.text  # D3: the caveat is not cited text


def test_a_new_brunswick_override_is_no_longer_not_covered(capsys):
    out = run_ask(capsys, "--jurisdiction", "CA-NB")
    assert out.splitlines()[0] == "status: answer  jurisdiction: CA-NB  reason: -"


@pytest.mark.parametrize("topic", ["public_holidays", "vacation", "termination_notice"])
def test_a_new_brunswick_question_is_answered_with_the_cell_pinned_first(ports, topic):
    out = answer(Request(QUESTIONS[topic], *WORKER, None, AS_OF), ports, load_locale("en"))
    pinned = CELLS[topic][1]
    assert (out.status, out.jurisdiction) == ("answer", "CA-NB")
    retrieve = next(s for s in out.trace if s["step"] == "retrieve")
    assert retrieve["pinned"] == pinned
    assert [c["section_id"] for c in out.citations][:len(pinned)] == pinned


def test_new_brunswick_severance_is_answered_from_the_termination_cell_with_the_absent_line(ports):
    out = answer(Request(QUESTIONS["severance_pay"], *WORKER, None, AS_OF), ports, load_locale("en"))
    topic = next(s for s in out.trace if s["step"] == "topic")
    assert (out.status, out.jurisdiction) == ("answer", "CA-NB")
    assert (topic["topic"], topic["cell_status"], topic["fallback"]) == ("severance_pay", "not_applicable",
                                                                           "termination_notice")
    assert out.text.startswith(load_locale("en")["absent.severance_pay.CA-NB"])


def test_a_daily_overtime_question_is_not_answered_from_a_cell_the_act_does_not_settle(ports):
    out = answer(Request("I worked 10 hours in one day. Am I owed daily overtime?", *WORKER, None, AS_OF),
                 ports, load_locale("en"))
    assert out.status == "refusal" and out.jurisdiction == "CA-NB"


def test_a_date_before_the_consolidation_is_outside_the_window(ports):
    out = answer(Request(OVERTIME, None, None, "CA-NB", date(2026, 6, 11)), ports, load_locale("en"))
    assert (out.status, out.reason_code) == ("refusal", "OUTSIDE_CONSOLIDATION")


def _flags(who):
    return [who[0], "--employer", who[1]]


def test_the_overtime_probe_accepts_the_sections_that_carry_the_rate():
    """Verifier pass 1 on #204: the 44-hour and 1.5x rule is made under s. 9 (N.B. Reg. 2022-15), so
    the probe's expected sections include s. 9(1)(c) and (d), not only ss. 15(1) and 16."""
    import csv
    with (ROOT / "data" / "probes" / "question_section.csv").open(encoding="utf-8") as f:
        expected = {r["section_id"] for r in csv.DictReader(f) if r["jurisdiction"] == "CA-NB"}
    assert {"nb-esa-1982:s9(1)(c)", "nb-esa-1982:s9(1)(d)"} <= expected
