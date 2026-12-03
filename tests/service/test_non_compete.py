"""DESIGN 5.24: non-compete agreements. Ontario answers from ESA 2000 s. 67.2, quoting the rule and both
exceptions; the loaded BC, Alberta and federal statutes are silent, and the refusal says so."""
import json
from datetime import date
from pathlib import Path

import pytest

from jurisengine.checks.cells import check_cells
from jurisengine.checks.locales import check_locales
from jurisengine.service.adapters import open_ports
from jurisengine.service.generators import generator_named
from jurisengine.service.locale import load_locale
from jurisengine.service.pipeline import Request, answer
from jurisengine.service.topics import classify, load_topic_rules
from jurisengine.snapshot import build_snapshot

ROOT = Path(__file__).resolve().parents[2]
AS_OF = date(2026, 11, 12)
QUESTION = "Is the non-compete clause in my contract enforceable?"
ON_CELL = ["on-esa-2000:s67.2(1)", "on-esa-2000:s67.2(3)", "on-esa-2000:s67.2(4)"]


@pytest.fixture(scope="module")
def ports():
    with open_ports("memory", ROOT / "data" / "corpus", ROOT / "data" / "seed", "en") as opened:
        yield opened


def ask(ports, person, employer, question=QUESTION):
    request = Request(question, person, employer, None, AS_OF)
    return answer(request, ports, load_locale("en"), generator_named("extractive"))


def topic_step(outcome):
    return next(step for step in outcome.trace if step["step"] == "topic")


def test_ontario_answers_with_the_prohibition_and_both_exceptions_quoted(ports):
    outcome = ask(ports, "p-ana", "e-on")
    assert (outcome.status, outcome.jurisdiction, outcome.reason_code) == ("answer", "CA-ON", None)
    assert topic_step(outcome)["topic"] == "non_compete"
    assert [c["section_id"] for c in outcome.citations] == ON_CELL
    for section_id in ON_CELL:
        assert ports.provision_text(section_id, AS_OF).split(" 2021, c. 35")[0] in outcome.text


def test_ontario_answer_carries_the_deemed_in_force_date_as_a_caveat(ports):
    # verifier pass 1 on #150: an agreement signed before Part XV.1 came into force got no warning
    outcome = ask(ports, "p-ana", "e-on", "I signed a non-compete in 2019, is it valid?")
    assert outcome.status == "answer"
    assert outcome.caveats == [load_locale("en")["caveat.non_compete.CA-ON"]]
    assert "October 25, 2021" in outcome.caveats[0] and "before that date" in outcome.caveats[0]


@pytest.mark.parametrize("person, employer, jurisdiction, statute", [
    ("p-ben", "e-bc", "CA-BC", "British Columbia's Employment Standards Act"),
    ("p-abw", "e-abw", "CA-AB", "Alberta's Employment Standards Code"),
    ("p-chen", "e-bank", "CA", "Part III of the Canada Labour Code"),
])
def test_a_silent_statute_is_refused_not_applicable_with_its_own_line(ports, person, employer, jurisdiction, statute):
    outcome = ask(ports, person, employer)
    assert (outcome.status, outcome.jurisdiction, outcome.reason_code) == ("refusal", jurisdiction, "NOT_APPLICABLE")
    assert outcome.text == load_locale("en")[f"silent.non_compete.{jurisdiction}"]
    assert statute in outcome.text and "no provision on non-compete agreements" in outcome.text
    assert outcome.citations == []
    assert "on-esa-2000" not in json.dumps(outcome.trace) and "67.2" not in outcome.text


def test_the_bc_refusal_cites_no_ontario_text(ports):
    outcome = ask(ports, "p-ben", "e-bc")
    assert not any(c["section_id"].startswith("on-esa-2000:") for c in outcome.citations)
    assert "Ontario" not in outcome.text


@pytest.mark.parametrize("question", [
    QUESTION, "I noticed my employment contract has a non-compete clause",
    "Are non-competition agreements allowed?", "My contract has two non-competes; are they valid?",
    "Is my non compete valid?",
])
def test_non_compete_wordings_are_placed_in_the_topic_and_answered_in_ontario(ports, question):
    # verifier pass 2 on #150: a word the topic accepts must also be answered end to end in Ontario
    assert classify(question, load_topic_rules("en")) == "non_compete"
    outcome = ask(ports, "p-ana", "e-on", question)
    assert outcome.status == "answer" and [c["section_id"] for c in outcome.citations] == ON_CELL


@pytest.mark.parametrize("question", ["Is my noncompete valid?", "Can my employer make me sign a noncompete?"])
def test_the_one_word_spelling_is_not_placed_in_the_topic(question):
    # retrieval never matches "noncompete" to the statute's "non-compete", so the gate refuses it
    # rather than placing it in a topic it cannot answer (DESIGN 5.24 limits)
    assert classify(question, load_topic_rules("en")) != "non_compete"


def test_a_question_on_non_compete_and_termination_is_ambiguous(ports):
    outcome = ask(ports, "p-ana", "e-on", "I was fired; is my non-compete still enforceable?")
    assert (outcome.status, outcome.reason_code) == ("refusal", "NO_SUPPORT")
    assert sorted(topic_step(outcome)["matched"]) == ["non_compete", "termination_notice"]


def test_the_four_cells_pass_check_cells_and_the_locale_check():
    snapshot = build_snapshot(ROOT / "data" / "corpus", ROOT / "data" / "seed")
    cells = {c["jurisdiction"]: c["status"] for c in snapshot["topic_cell"] if c["topic"] == "non_compete"}
    assert cells == {"CA-ON": "confirmed", "CA-BC": "not_applicable", "CA-AB": "not_applicable", "CA": "not_applicable"}
    links = sorted(link["section_id"] for link in snapshot["topic_cell_section"] if link["topic"] == "non_compete")
    assert links == ON_CELL
    assert check_cells(snapshot, AS_OF) == []
    locale = json.loads((ROOT / "locales" / "en.json").read_text(encoding="utf-8"))
    assert check_locales(snapshot, {"en": locale}) == []
    for jurisdiction in ("CA-BC", "CA-AB", "CA"):
        assert f"silent.non_compete.{jurisdiction}" in locale

