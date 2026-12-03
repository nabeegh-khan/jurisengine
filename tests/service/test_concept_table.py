"""The concept table (DESIGN 5.18): term rows carry a language, and a topic with no cell in the
resolved jurisdiction is never answered: NOT_COVERED naming the governing instrument when a
concept_scope row exists, NO_SUPPORT otherwise, and nothing is retrieved either way."""
import csv
from dataclasses import replace
from datetime import date
from pathlib import Path

import pytest

from jurisengine.service.concepts import ConceptScope, load_concept_scope
from jurisengine.service.generator import Retrieved
from jurisengine.service.locale import load_locale
from jurisengine.service.memory_ports import MemoryPorts
from jurisengine.service.pipeline import Instrument, Request, answer
from jurisengine.service.terms import TermPair, load_term_pairs, match_pairs
from jurisengine.service.topics import load_topic_rules

from test_pipeline import FakePorts

ROOT = Path(__file__).resolve().parents[2]
AS_OF = date(2026, 11, 12)
FEDERAL = ("p-chen", "e-bank")
ONTARIO = ("p-ana", "e-on")
ALBERTA = ("p-abw", "e-abw")
LOADED = ("CA-ON", "CA-BC", "CA", "CA-AB")  # the jurisdictions with an ingested instrument
HOLIDAY_FR = "Est-ce que je suis payé pour les jours fériés ?"
WHMIS = "Do I need WHMIS training to work with hazardous products?"


@pytest.fixture(scope="module")
def ports():
    return MemoryPorts.from_files(sorted((ROOT / "data" / "corpus").glob("*.txt")), ROOT / "data" / "seed", "en")


def ask(ports, question, who):
    return answer(Request(question, who[0], who[1], None, AS_OF), ports, load_locale("en"))


def steps(outcome):
    return [s["step"] for s in outcome.trace]


def step(outcome, name):
    return next(s for s in outcome.trace if s["step"] == name)


# Test 1: a term row in another language routes only within its own jurisdiction.

def test_term_rows_carry_term_and_lang_and_the_three_french_rows_keep_their_values():
    assert [(p.id, p.jurisdiction, p.term_en, p.term, p.lang, p.topic) for p in load_term_pairs()] == [
        ("ca-overtime", "CA", "overtime", "heures supplémentaires", "fr", "overtime_weekly"),
        ("ca-general-holiday", "CA", "general holiday", "jours fériés", "fr", "public_holidays"),
        ("ca-vacation-pay", "CA", "vacation pay", "indemnité de congé annuel", "fr", "vacation"),
    ]


def test_an_english_row_matches_only_in_its_own_jurisdiction():
    row = TermPair("ab-test", "CA-AB", "ab-esc-2000", "ab-esc-2000:s25", "AB ESC, s. 25", "general holiday",
                   "stat day", "en", "public_holidays", "https://ab", "2026-11-13")
    assert match_pairs("Am I paid for a stat day?", [row], "CA-AB") == [row]
    assert match_pairs("Am I paid for a stat day?", [row], "CA-ON") == []


def test_the_french_row_routes_the_federal_worker_and_not_the_alberta_worker(ports):
    federal, alberta = ask(ports, HOLIDAY_FR, FEDERAL), ask(ports, HOLIDAY_FR, ALBERTA)
    assert (federal.status, federal.jurisdiction) == ("answer", "CA")
    assert [t["id"] for t in step(federal, "topic")["terms"]] == ["ca-general-holiday"]
    assert step(federal, "topic")["terms"][0]["term"] == "jours fériés"
    assert (alberta.status, alberta.jurisdiction, alberta.reason_code) == ("refusal", "CA-AB", "NO_SUPPORT")
    assert "terms" not in step(alberta, "topic") and "retrieve" not in steps(alberta)


# Test 3: WHMIS for an Ontario worker.

def test_whmis_for_an_ontario_worker_is_not_covered_naming_the_regulation(ports):
    out = ask(ports, WHMIS, ONTARIO)
    rows = [r for r in load_concept_scope() if (r.topic, r.jurisdiction) == ("whmis", "CA-ON")]
    assert rows, "the shipped file has an Ontario WHMIS row"
    assert (out.status, out.jurisdiction, out.reason_code) == ("refusal", "CA-ON", "NOT_COVERED")
    assert out.citations == []
    assert [(r["citation"], r["url"]) for r in out.scope_refs] == [(r.citation, r.url) for r in rows]
    assert "retrieve" not in steps(out)
    locale = load_locale("en")
    assert locale["topic.whmis"] in out.text and rows[0].citation in out.text


def test_whmis_without_a_concept_row_is_no_support_and_nothing_is_retrieved(ports):
    bare = MemoryPorts.from_files(sorted((ROOT / "data" / "corpus").glob("*.txt")), ROOT / "data" / "seed", "en")
    bare._concepts = ()
    out = ask(bare, WHMIS, ONTARIO)
    assert (out.status, out.reason_code, out.scope_refs) == ("refusal", "NO_SUPPORT", [])
    assert "retrieve" not in steps(out)


def test_a_concept_row_of_another_jurisdiction_does_not_apply():
    row = ConceptScope("whmis", "CA-BC", "BC citation", "https://bc", "2026-11-13", "x", "en")
    fake = ConceptFake(topic="whmis", concepts=[row])
    out = answer(Request("q", None, None, "CA-ON", AS_OF), fake, load_locale("en"))
    assert (out.reason_code, out.scope_refs) == ("NO_SUPPORT", [])


# Test 4: every topic and loaded jurisdiction without a cell is refused before retrieval.

class ConceptFake(FakePorts):
    def __init__(self, topic, concepts=(), cells=None):
        super().__init__(topic=topic, cells=cells or {},
                         hits=[Retrieved("on-esa-2000:s22(1)", "ESA 2000, s. 22(1)", "Overtime after 44 hours.", 9.0)])
        self._concepts = list(concepts)
        self.retrieved = 0

    def instruments(self, jurisdiction):  # Alberta is loaded too
        if jurisdiction == "CA-AB":
            return [Instrument("ab-esc-2000", "ingested", "place_of_work_ab", "AB ESC, s. 2(1)", "https://ab")]
        return super().instruments(jurisdiction)

    def concept_scope(self, topic, jurisdiction):
        return [c for c in self._concepts if (c.topic, c.jurisdiction) == (topic, jurisdiction)]

    def retrieve(self, question, jurisdiction, as_of, needed=2):
        self.retrieved += 1
        return super().retrieve(question, jurisdiction, as_of)


def seed_cells():
    with (ROOT / "data" / "seed" / "topic_cell.csv").open(encoding="utf-8") as handle:
        return {(r["topic"], r["jurisdiction"]): r["status"] for r in csv.DictReader(handle)}


def pairs_without_a_cell():
    cells = seed_cells()
    topics = sorted({r["topic"] for r in load_topic_rules("en")})
    return [(t, j) for t in topics for j in LOADED if (t, j) not in cells]


@pytest.mark.parametrize("topic,jurisdiction", pairs_without_a_cell())
def test_a_topic_with_no_cell_is_never_answered(topic, jurisdiction):
    concepts = [c for c in load_concept_scope() if (c.topic, c.jurisdiction) == (topic, jurisdiction)]
    fake = ConceptFake(topic, concepts)
    out = answer(Request("q", None, None, jurisdiction, AS_OF), fake, load_locale("en"))
    assert out.status == "refusal"
    assert out.reason_code == ("NOT_COVERED" if concepts else "NO_SUPPORT")
    assert fake.retrieved == 0 and "retrieve" not in steps(out)


def test_the_enumeration_covers_every_new_topic_in_every_loaded_jurisdiction():
    missing = set(pairs_without_a_cell())
    for topic in ("whmis", "ohs_awareness", "workplace_harassment", "accessibility",
                  "workplace_privacy", "cybersecurity"):
        assert {(topic, j) for j in LOADED} <= missing


def test_a_topic_with_a_confirmed_cell_still_retrieves():
    fake = ConceptFake("overtime_weekly", cells={("overtime_weekly", "CA-ON"): "confirmed"})
    out = answer(Request("How much overtime for 46 hours?", None, None, "CA-ON", AS_OF), fake, load_locale("en"))
    assert out.status == "answer" and fake.retrieved == 1


def test_the_concept_refusal_names_every_row_and_never_cites():
    rows = [ConceptScope("workplace_harassment", "CA-ON", "Act A, s. 1", "https://a", "2026-11-13", "t", "en"),
            ConceptScope("workplace_harassment", "CA-ON", "Reg B, s. 2", "https://b", "2026-11-13", "t", "en")]
    out = answer(Request("q", None, None, "CA-ON", AS_OF), ConceptFake("workplace_harassment", rows),
                 load_locale("en"))
    assert out.reason_code == "NOT_COVERED" and out.citations == []
    assert [r["citation"] for r in out.scope_refs] == ["Act A, s. 1", "Reg B, s. 2"]
    assert "Act A, s. 1" in out.text and "Reg B, s. 2" in out.text
    assert step(out, "concept_scope")["topic"] == "workplace_harassment"


def test_the_shipped_concept_rows_load_with_their_columns():
    rows = load_concept_scope()
    assert rows and all(isinstance(r, ConceptScope) for r in rows)
    assert all(r.lang in ("en", "fr") for r in rows)
    assert replace(rows[0], term="x").term == "x"


def test_both_adapters_read_the_same_concept_rows(ports):  # DESIGN 5.18: the Postgres adapter in step
    from jurisengine.service.pg_ports import PgPorts
    pg = PgPorts(None, "en")  # concept rows are a data file; no connection is used
    for row in load_concept_scope():
        assert pg.concept_scope(row.topic, row.jurisdiction) == ports.concept_scope(row.topic, row.jurisdiction) != []
