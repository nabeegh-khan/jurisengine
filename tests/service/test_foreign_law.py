"""DESIGN 5.19 part 3 (redesigned after PR #120's three reviews) and part 4.

Refusal: a question naming or citing a foreign statute is refused NOT_COVERED, nothing retrieved
or cited. Caveat: a question that only mentions a foreign place with a law word is answered under
the resolved Canadian law with a caveat that the foreign law is not covered. Part 4: the validator
blocks a foreign citation and foreign numbers."""
from datetime import date
from pathlib import Path

import pytest

from jurisengine.service.locale import load_locale
from jurisengine.service.memory_ports import MemoryPorts
from jurisengine.service.pipeline import Request, answer
from jurisengine.service.validator import validate_citations, validate_numbers

ROOT = Path(__file__).resolve().parents[2]
AS_OF = date(2026, 11, 12)


@pytest.fixture(scope="module")
def ports():
    return MemoryPorts.from_files(sorted((ROOT / "data" / "corpus").glob("*.txt")), ROOT / "data" / "seed", "en")


def ask(ports, question, person="p-ana", employer="e-on"):
    return answer(Request(question, person, employer, None, AS_OF), ports, load_locale("en"))


def steps(outcome):
    return [s["step"] for s in outcome.trace]


def foreign_caveat(outcome):
    text = load_locale("en")["notice.foreign_law"]
    return [c for c in outcome.caveats if c.startswith(text.split("{")[0])]


# Refusal: a named or cited foreign statute (no false refusal in three review rounds of #120).
@pytest.mark.parametrize("question", [
    "Under the FLSA, am I owed overtime after 40 hours?",
    "What does the Fair Labor Standards Act say about overtime?",
    "Under the Fair Labour Standards Act, am I owed overtime?",
    "Am I owed overtime under the California Labor Code?",
    "How does New York labor law handle overtime?",
    "Does the UK Employment Rights Act give me overtime pay?",
    "Does 29 U.S.C. 207 give me overtime after 40 hours?",
    "Selon la loi californienne, ai-je droit à des heures supplémentaires ?",
])
def test_a_named_foreign_statute_is_refused_and_cites_nothing(ports, question):
    out = ask(ports, question)
    assert (out.status, out.reason_code, out.citations) == ("refusal", "NOT_COVERED", [])
    assert "retrieve" not in steps(out)
    assert "Canad" in out.text


# Caveat: a foreign place with a law word; the answer is Ontario's, with the caveat.
@pytest.mark.parametrize("question", [
    "What does Texas law say about overtime after 40 hours?",
    "Under U.S. law, when is overtime owed?",
    "Under US law, am I owed overtime after 40 hours?",
    "Under American labour law, am I owed overtime?",
    "Under Texas statutes, am I owed overtime after 44 hours in a week?",
    "Under Mexican labour law, am I owed overtime?",
])
def test_a_foreign_place_with_a_law_word_is_answered_with_the_caveat(ports, question):
    out = ask(ports, question)
    assert (out.status, out.jurisdiction) == ("answer", "CA-ON")
    assert foreign_caveat(out)
    assert all(c["section_id"].startswith("on-esa-2000:") for c in out.citations)


# Canadian questions: never refused for foreign law (background, contrast, compounds, pronouns).
@pytest.mark.parametrize("question", [
    "Can you tell us law on overtime after 44 hours in a week?",
    "I moved from California. Am I owed overtime after 44 hours in a week?",
    "My employer is an American company. Am I owed overtime after 44 hours in a week?",
    "I work at a New York law firm's Toronto office. Am I owed overtime after 44 hours in a week?",
    "I studied law in Texas and now work in Toronto. Am I owed overtime after 44 hours in a week?",
    "I studied American law. Am I owed overtime after 44 hours in a week?",
    "Under Ontario law, not Texas law, when is overtime owed after 44 hours in a week?",
    "Can you share with us law on overtime after 44 hours in a week?",
])
def test_a_canadian_question_is_never_refused_for_foreign_law(ports, question):
    out = ask(ports, question)
    assert (out.status, out.jurisdiction) == ("answer", "CA-ON")


@pytest.mark.parametrize("question", [
    "Can you tell us law on overtime after 44 hours in a week?",
    "I moved from California. Am I owed overtime after 44 hours in a week?",
    "Can you share with us law on overtime after 44 hours in a week?",
])
def test_no_caveat_without_a_foreign_place_and_law_word(ports, question):
    assert foreign_caveat(ask(ports, question)) == []


def test_the_validator_refuses_a_citation_that_was_not_retrieved():
    problems = validate_citations(["us-flsa:s207"], {"on-esa-2000:s22(1)"}, lambda _id: None,
                                  "CA-ON", AS_OF)
    assert problems and problems[0][0] == "us-flsa:s207"


def test_the_validator_refuses_numbers_of_a_foreign_statute(ports):
    section = next(s for s in ports._sections if s.ref.id == "on-esa-2000:s22(1)")
    problems = validate_numbers("Overtime is owed under 29 U.S.C. 207 after 40 hours.",
                                ["ESA 2000, s. 22(1)"], [section.quote])
    assert {"ungrounded_number:29", "ungrounded_number:207"} <= {p[1] for p in problems}


# Verifier pass 1 on #120 (13 Nov): French place-and-law phrases, background statutes, misses,
# law firms.
@pytest.mark.parametrize("question", [
    "J'ai étudié le droit américain. Ai-je droit à des heures supplémentaires après 44 heures par semaine ?",
    "Contrairement à la loi américaine, ai-je droit à des heures supplémentaires après 44 heures par semaine ?",
    "I used to work under the FLSA but now work in Toronto. Am I owed overtime after 44 hours in a week?",
    "My contract was drafted under the UK Employment Rights Act, but I work in Ontario. Am I owed overtime after 44 hours in a week?",
])
def test_a_foreign_mention_beside_canadian_facts_gets_the_notice_not_a_refusal(ports, question):
    out = ask(ports, question)
    assert out.reason_code != "NOT_COVERED"
    assert "foreign_law" not in steps(out)


@pytest.mark.parametrize("question", [
    "Under F.L.S.A., am I owed overtime after 40 hours?",
    "Under the NY Labor Law, am I owed overtime after 40 hours?",
    "How does New York Labour Law handle overtime?",
    "Under the Fair Work Act 2009, am I owed overtime?",
    "Under the Working Time Regulations 1998, am I owed overtime?",
    "Does 29 USC 207 give me overtime after 40 hours?",
    "Does California Labour Code section 510 give me overtime?",
    "Selon le Code du travail de la Californie, ai-je droit à des heures supplémentaires ?",
])
def test_more_foreign_statute_forms_are_refused(ports, question):
    out = ask(ports, question)
    assert (out.status, out.reason_code, out.citations) == ("refusal", "NOT_COVERED", [])


def test_the_refusal_names_the_statute_and_says_how_to_ask_again(ports):
    out = ask(ports, "I studied the Fair Labor Standards Act in school. Am I owed overtime?")
    assert out.reason_code == "NOT_COVERED"
    assert "fair labor standards act" in out.text.lower() and "without" in out.text


@pytest.mark.parametrize("question", [
    "Under the laws of the United States, am I owed overtime after 44 hours in a week?",
    "Under the wage law of Illinois, am I owed overtime after 44 hours in a week?",
])
def test_law_of_a_foreign_place_gets_the_notice(ports, question):
    assert foreign_caveat(ask(ports, question))


@pytest.mark.parametrize("question", [
    "I'm a paralegal at an American law firm in Toronto. Am I owed overtime after 44 hours in a week?",
    "I work at a New York law firm's Toronto office. Am I owed overtime after 44 hours in a week?",
    "My employer cites USC policy. Am I owed overtime after 44 hours in a week?",
])
def test_no_notice_or_refusal_for_a_law_firm_or_a_bare_usc(ports, question):
    out = ask(ports, question)
    assert out.status == "answer" and foreign_caveat(out) == []


# Verifier pass 2 on #120 (13 Nov).
@pytest.mark.parametrize("question", [
    "I used to work under the FLSA but now work in Toronto. Am I owed overtime after 44 hours in a week?",
    "My contract was drafted under the UK Employment Rights Act, but I work in Ontario. Am I owed overtime after 44 hours in a week?",
    "I used to work under the FLSA, now I work in BC. Am I owed overtime after 44 hours in a week?",
    "I used to work under the FLSA, now I work in Brampton. Am I owed overtime after 44 hours in a week?",
    "My US employer says US law applies. Am I owed overtime after 44 hours in a week?",
])
def test_these_answers_carry_the_notice(ports, question):
    out = ask(ports, question)
    assert out.status == "answer" and foreign_caveat(out)


@pytest.mark.parametrize("question", [
    "Under the laws of British Columbia, am I owed overtime after 44 hours in a week?",
    "Under the statutes of British Columbia, am I owed overtime after 44 hours in a week?",
    "I went to Texas law school. Am I owed overtime after 44 hours in a week?",
    "We hired 10 USC students. Am I owed overtime after 44 hours in a week?",
])
def test_no_notice_or_refusal_on_these_canadian_questions(ports, question):
    out = ask(ports, question)
    assert out.status == "answer" and foreign_caveat(out) == []


@pytest.mark.parametrize("question", [
    "Am I owed overtime under California's Labor Code?",
    "Under F.L.S.A am I owed overtime after 40 hours?",
    "Under 29 U.S. Code 207 am I owed overtime?",
])
def test_possessive_and_spelling_forms_of_a_statute_are_refused(ports, question):
    assert ask(ports, question).reason_code == "NOT_COVERED"


def test_a_possessive_place_with_a_law_word_gets_the_notice(ports):
    assert foreign_caveat(ask(ports, "Under California's labor law, am I owed overtime after 44 hours in a week?"))


def test_the_refusal_quotes_the_statute_as_written(ports):
    assert '"FLSA"' in ask(ports, "Under the FLSA, am I owed overtime after 40 hours?").text


# Verifier pass 3 on #120 (13 Nov).
@pytest.mark.parametrize("question", [
    "Under the Texas Labor Code, am I owed overtime after 40 hours?",
    "Under the Labor Code of California, am I owed overtime after 40 hours?",
    "Under the Fair Work Act, I work in Victoria. Am I owed overtime after 38 hours?",
])
def test_a_state_labor_code_or_an_ambiguous_place_is_refused(ports, question):
    assert ask(ports, question).reason_code == "NOT_COVERED"


@pytest.mark.parametrize("question", [
    "CAN YOU TELL US LAW ON OVERTIME AFTER 44 HOURS IN A WEEK?",
    "Our HR team cites U.S.C. guidance. Am I owed overtime after 44 hours in a week?",
])
def test_capitals_and_a_bare_usc_neither_refuse_nor_notice(ports, question):
    out = ask(ports, question)
    assert out.reason_code != "NOT_COVERED" and foreign_caveat(out) == []


@pytest.mark.parametrize("question", [
    "Under the Labour Code of British Columbia, am I owed overtime after 44 hours in a week?",
    "Is the labour code of the British Columbia government like Ontario's? Am I owed overtime after 44 hours in a week?",
])
def test_labour_code_of_british_columbia_is_not_foreign(ports, question):
    out = ask(ports, question)
    assert out.reason_code != "NOT_COVERED" and foreign_caveat(out) == []
