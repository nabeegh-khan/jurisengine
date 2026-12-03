"""A French-worded question routed through a term pair (DESIGN 5.13), on the memory adapter
with the real fixtures and seed files."""
import csv
from datetime import date
from pathlib import Path

import pytest

from jurisengine.service.locale import load_locale
from jurisengine.service.memory_ports import MemoryPorts
from jurisengine.service.pipeline import Request, answer

ROOT = Path(__file__).resolve().parents[2]
AS_OF = date(2026, 11, 12)
FEDERAL = ("p-chen", "e-bank")
ONTARIO = ("p-ana", "e-on")
QUEBEC = ("p-eve", "e-qc")
FRENCH = "J'ai travaillé 46 heures cette semaine. Ai-je droit à des heures supplémentaires ?"
ENGLISH = "I worked 46 hours this week. Am I entitled to overtime?"
PER_ROW = [  # one question per row: (question, pair id, English term, topic, pinned sections)
    (FRENCH, "ca-overtime", "overtime", "overtime_weekly",
     ["ca-clc-1985:s169(1)", "ca-clc-1985:s174(1)"]),
    ("Est-ce que je suis payé pour les jours fériés ?", "ca-general-holiday", "general holiday",
     "public_holidays", ["ca-clc-1985:s192", "ca-clc-1985:s196(1)"]),
    ("Combien d'indemnité de congé annuel me doit-on ?", "ca-vacation-pay", "vacation pay",
     "vacation", ["ca-clc-1985:s184"]),
]


@pytest.fixture(scope="module")
def ports():
    return MemoryPorts.from_files(sorted((ROOT / "data" / "corpus").glob("*.txt")), ROOT / "data" / "seed", "en")


def ask(ports, question, who=FEDERAL):
    return answer(Request(question, who[0], who[1], None, AS_OF), ports, load_locale("en"))


def step(outcome, name):
    return next(s for s in outcome.trace if s["step"] == name)


def test_the_french_question_and_its_english_wording_reach_the_same_topic_and_pinned_sections(ports):
    french, english = ask(ports, FRENCH), ask(ports, ENGLISH)
    for out in (french, english):
        assert (out.status, out.jurisdiction) == ("answer", "CA")
        assert step(out, "topic")["topic"] == "overtime_weekly"
    pinned = step(english, "retrieve")["pinned"]
    assert pinned == step(french, "retrieve")["pinned"] == ["ca-clc-1985:s169(1)", "ca-clc-1985:s174(1)"]
    for out in (french, english):  # pinned first; what follows can differ (the query differs)
        assert [c["section_id"] for c in out.citations][:len(pinned)] == pinned


def test_the_trace_carries_the_matching_pair_and_the_query(ports):
    out = ask(ports, FRENCH)
    assert step(out, "topic")["terms"] == [{"id": "ca-overtime", "term": "heures supplémentaires",
                                            "term_en": "overtime", "source_citation": "CLC, s. 166"}]
    assert step(out, "retrieve")["query"] == "overtime"


def test_the_first_caveat_is_the_notice_naming_both_terms_and_the_source(ports):
    out = ask(ports, FRENCH)
    notice = load_locale("en")["notice.term_pair"].format(
        term_fr="heures supplémentaires", term_en="overtime", source="CLC, s. 166")
    assert out.caveats[0] == notice
    assert "heures supplémentaires" in notice and "overtime" in notice and "CLC, s. 166" in notice
    assert out.caveats[1:] == ask(ports, ENGLISH).caveats  # the cell's own caveat follows


def test_the_answer_text_is_the_english_template_with_english_quotes(ports):
    out = ask(ports, FRENCH)
    assert out.text.startswith("Under the law of Canada (federal) in force on 2026-11-12")  # DESIGN 5.34
    assert "heures" not in out.text


@pytest.mark.parametrize("question,pair,term,topic,pinned", PER_ROW)
def test_one_question_per_row_routes_to_that_rows_topic(ports, question, pair, term, topic, pinned):
    assert ports.classify(question) is None  # the English rules place it in no topic
    out = ask(ports, question)
    assert (out.status, out.jurisdiction, out.reason_code) == ("answer", "CA", None)
    assert step(out, "topic")["topic"] == topic
    assert [t["id"] for t in step(out, "topic")["terms"]] == [pair]
    assert step(out, "retrieve")["query"] == term
    assert step(out, "retrieve")["pinned"] == pinned
    assert [c["section_id"] for c in out.citations][:len(pinned)] == pinned


def test_the_ontario_worker_is_refused_no_support(ports):
    out = ask(ports, FRENCH, ONTARIO)
    assert (out.status, out.jurisdiction, out.reason_code) == ("refusal", "CA-ON", "NO_SUPPORT")
    assert "terms" not in step(out, "topic")


def test_the_quebec_worker_is_refused_not_covered(ports):
    out = ask(ports, FRENCH, QUEBEC)
    assert (out.status, out.jurisdiction, out.reason_code) == ("refusal", "CA-QC", "NOT_COVERED")


def test_a_french_question_with_no_matching_pair_is_refused_no_support(ports):
    out = ask(ports, "Ai-je droit à des congés de maladie payés ?")
    assert (out.status, out.reason_code) == ("refusal", "NO_SUPPORT")
    assert "terms" not in step(out, "topic")


def test_a_question_matching_pairs_of_two_topics_is_refused_no_support(ports):
    out = ask(ports, "Les heures supplémentaires sont-elles payées pendant les jours fériés ?")
    assert (out.status, out.reason_code) == ("refusal", "NO_SUPPORT")
    assert step(out, "topic")["topic"] is None
    assert [t["id"] for t in step(out, "topic")["terms"]] == ["ca-overtime", "ca-general-holiday"]


def english_questions():
    out = []
    for folder in ("seed", "probes"):
        with (ROOT / "data" / folder / "question.csv").open(encoding="utf-8") as handle:
            out += [row for row in csv.DictReader(handle) if row["lang"] == "en"]
    return out


def test_no_english_question_carries_terms_or_query_in_its_trace(ports):
    rows = english_questions()
    assert len(rows) > 40
    for row in rows:
        facts = bool(row["person_id"] and row["employer_id"])
        request = Request(row["text"], row["person_id"] or None, row["employer_id"] or None,
                          None if facts else (row["jurisdiction"] or None), AS_OF)
        out = answer(request, ports, load_locale("en"))
        for s in out.trace:
            assert "terms" not in s and "query" not in s, (row["id"], s)
        assert not any("French" in c for c in out.caveats), row["id"]


def test_the_term_lines_of_a_two_topic_question_say_no_single_topic(ports):
    from jurisengine.service.trace_print import format_outcome
    out = ask(ports, "Les heures supplémentaires sont-elles payées pendant les jours fériés ?")
    terms = [line.strip() for line in format_outcome(out).splitlines() if line.strip().startswith("term:")]
    assert terms == ['term: "heures supplémentaires" = "overtime" (CLC, s. 166) -> no single topic',
                     'term: "jours fériés" = "general holiday" (CLC, s. 166) -> no single topic']


# Mixed wording (DESIGN 5.13, pipeline step 1): the English rules and the pairs are read together.

def test_an_english_question_ambiguous_on_its_own_stays_refused_when_a_pair_matches(ports):
    out = ask(ports, "Do I get vacation pay on my severance? indemnité de congé annuel")
    assert (out.status, out.reason_code) == ("refusal", "NO_SUPPORT")
    assert step(out, "topic")["topic"] is None
    assert [t["id"] for t in step(out, "topic")["terms"]] == ["ca-vacation-pay"]


def test_an_english_topic_and_a_pair_of_another_topic_are_refused(ports):
    out = ask(ports, "Is overtime paid on jours fériés?")
    assert (out.status, out.reason_code) == ("refusal", "NO_SUPPORT")
    assert step(out, "topic")["topic"] is None
    assert [t["id"] for t in step(out, "topic")["terms"]] == ["ca-general-holiday"]


class NoPairs:
    """The same adapter with no term pairs: the English-only path."""

    def __init__(self, ports):
        self._ports = ports

    def __getattr__(self, name):
        return getattr(self._ports, name)

    def term_pairs(self):
        return ()


def test_a_mixed_question_whose_english_topic_is_the_pairs_topic_takes_the_english_path(ports):
    question = "Am I owed overtime for heures supplémentaires after 46 hours this week?"
    mixed, english_only = ask(ports, question), ask(NoPairs(ports), question)
    assert (mixed.status, step(mixed, "topic")["topic"]) == ("answer", "overtime_weekly")
    assert mixed.trace == english_only.trace
    assert (mixed.text, mixed.citations, mixed.caveats) == (english_only.text, english_only.citations,
                                                            english_only.caveats)


def test_a_french_question_about_something_else_is_placed_in_the_pairs_topic(ports):
    """Stated false acceptance (DESIGN 5.13 limits): no French rule names dismissal, so the
    question cannot become ambiguous; its English wording is refused as ambiguous (5.5)."""
    french = ask(ports, "J'ai été congédié la semaine dernière. Mon employeur me doit-il encore des heures supplémentaires ?")
    assert (french.status, step(french, "topic")["topic"]) == ("answer", "overtime_weekly")
    english = ask(ports, "I was fired last week. Does my employer still owe me overtime?")
    assert (english.status, english.reason_code) == ("refusal", "NO_SUPPORT")
