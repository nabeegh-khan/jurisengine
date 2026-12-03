"""The answer pipeline's decision order (DESIGN section 5, D3, D4, D6, D8)."""
from dataclasses import dataclass, field, replace
from datetime import date

from jurisengine.service.facts import Employment, Facts, Presence
from jurisengine.service.generator import Draft, Retrieved
from jurisengine.service.locale import load_locale
from jurisengine.service.pipeline import Instrument, Request, answer
from jurisengine.service.validator import SectionRef

AS_OF = date(2026, 11, 12)
INSTRUMENTS = {
    "CA-ON": [Instrument("on-esa-2000", "ingested", "work_location", "ESA 2000, s. 3(1)", "https://on")],
    "CA-BC": [Instrument("bc-esa-1996", "ingested", "sufficient_connection", "BC ESA, s. 3(1)", "https://bc")],
    "CA-QC": [Instrument("qc-als", "not_licensed", "qc_als_s2", "ALS, s. 2", "https://qc")],
    "CA": [Instrument("ca-clc-1985", "ingested", "federal_work", "CLC, s. 167(1)", "https://ca")],
}
S22 = Retrieved("on-esa-2000:s22(1)", "ESA 2000, s. 22(1)", "Overtime after 44 hours.", 1.0)
SECTIONS = {S22.section_id: SectionRef(S22.section_id, "CA-ON", date(2026, 1, 1), None)}


@dataclass
class FakePorts:
    facts_by_person: dict = field(default_factory=dict)
    hits: list = field(default_factory=lambda: [S22])
    topic: str | None = "overtime_weekly"
    # DESIGN 5.18: a topic with no cell is never answered, so the double's topic has a cell in
    # every loaded jurisdiction unless a test says otherwise
    cells: dict = field(default_factory=lambda: {("overtime_weekly", j): "confirmed"
                                                 for j in ("CA-ON", "CA-BC", "CA", "CA-AB")})
    out_of_force: bool = False
    pinned: list = field(default_factory=list)

    def facts(self, person_id, employer_id):
        return self.facts_by_person[(person_id, employer_id)]

    def instruments(self, jurisdiction):
        return INSTRUMENTS.get(jurisdiction, [])

    def instruments_for_rules(self, codes):
        return [i for group in INSTRUMENTS.values() for i in group if i.scope_rule in codes]

    def classify(self, question):
        return self.topic

    def cell_status(self, topic, jurisdiction):
        return self.cells.get((topic, jurisdiction))

    def retrieve(self, question, jurisdiction, as_of):
        return [h for h in self.hits if SECTIONS.get(h.section_id, SectionRef("", jurisdiction, None, None)).jurisdiction == jurisdiction]

    def cell_sections(self, topic, jurisdiction, as_of):
        return list(self.pinned)

    def exists_out_of_force(self, question, jurisdiction, as_of):
        return self.out_of_force

    def lookup(self, section_id):
        return SECTIONS.get(section_id)

    def topic_set(self, question):  # DESIGN 5.13: the set classify reduces
        return {self.topic} if self.topic else set()

    def term_pairs(self):  # DESIGN 5.13: no term pairs in this double
        return []

    def concept_scope(self, topic, jurisdiction):  # DESIGN 5.18: no concept rows in this double
        return []


def ask(ports, **kw):
    request = Request("How much overtime for 46 hours?", kw.get("person"), kw.get("employer"),
                      kw.get("jurisdiction"), AS_OF)
    return answer(request, ports, kw.get("locale") or load_locale("en"), generate=kw.get("generate"))


def ontario_worker():
    return {("p1", "e1"): Facts((Employment("CA-ON", False, "CA-ON", date(2025, 1, 1), None),), (), ())}


def test_ontario_worker_gets_an_answer_citing_s22():
    out = ask(FakePorts(facts_by_person=ontario_worker()), person="p1", employer="e1")
    assert (out.status, out.jurisdiction, out.reason_code) == ("answer", "CA-ON", None)
    assert [c["section_id"] for c in out.citations] == ["on-esa-2000:s22(1)"]
    assert [step["step"] for step in out.trace] == ["resolve", "coverage", "topic", "retrieve", "generate", "validate"]


def test_unresolved_refusal_names_scope_sections_not_citations():
    facts = {("p1", "e1"): Facts((Employment("CA-ON", False, None, date(2025, 1, 1), None),
                                  Employment("CA-BC", False, None, date(2025, 1, 1), None)), (), ())}
    out = ask(FakePorts(facts_by_person=facts), person="p1", employer="e1")
    assert (out.status, out.reason_code, out.citations) == ("refusal", "JURISDICTION_UNRESOLVED", [])
    assert {r["citation"] for r in out.scope_refs} == {"ESA 2000, s. 3(1)", "BC ESA, s. 3(1)"}


def test_quebec_override_is_not_covered_not_no_support():
    out = ask(FakePorts(), jurisdiction="CA-QC")
    assert (out.reason_code, out.jurisdiction) == ("NOT_COVERED", "CA-QC")
    assert [r["citation"] for r in out.scope_refs] == ["ALS, s. 2"]


def test_not_applicable_cell_refuses_before_retrieval():
    out = ask(FakePorts(topic="overtime_daily", cells={("overtime_daily", "CA-ON"): "not_applicable"}),
              jurisdiction="CA-ON")
    assert out.reason_code == "NOT_APPLICABLE"
    assert "retrieve" not in [s["step"] for s in out.trace]


def test_nothing_retrieved_is_no_support():
    assert ask(FakePorts(hits=[]), jurisdiction="CA-ON").reason_code == "NO_SUPPORT"


def test_only_out_of_force_matches_is_not_in_force():
    assert ask(FakePorts(hits=[], out_of_force=True), jurisdiction="CA-ON").reason_code == "NOT_IN_FORCE"


def test_bad_citation_is_blocked():
    def cite_bc(hits, jurisdiction, as_of, locale):
        return Draft("BC says 40 hours.", ["bc-esa-1996:s40(2)"])
    out = ask(FakePorts(), jurisdiction="CA-ON", generate=cite_bc)
    assert (out.status, out.reason_code, out.citations) == ("refusal", "CITATION_INVALID", [])
    validate = [s for s in out.trace if s["step"] == "validate"][0]
    assert validate["problems"] == [["bc-esa-1996:s40(2)", "not_retrieved"]]
    assert out.text and "BC says" not in out.text


def test_request_needs_facts_or_jurisdiction():
    out = ask(FakePorts())
    assert out.reason_code == "JURISDICTION_UNRESOLVED"


def test_facts_resolving_to_quebec_are_not_covered_with_scope_refs():
    # Employer present in Quebec: a Quebec home office alone is a candidate (DESIGN 5.3 rule 4).
    facts = {("p1", "e1"): Facts((Employment("CA-QC", False, "CA-QC", date(2025, 1, 1), None),), (),
                                 (Presence("CA-QC", "head_office", date(2025, 1, 1), None),))}
    out = ask(FakePorts(facts_by_person=facts), person="p1", employer="e1")
    assert (out.reason_code, out.jurisdiction) == ("NOT_COVERED", "CA-QC")
    assert [r["citation"] for r in out.scope_refs] == ["ALS, s. 2"]


def test_unknown_jurisdiction_override_is_an_input_error():
    import pytest
    with pytest.raises(ValueError, match="XX-ZZ"):
        ask(FakePorts(), jurisdiction="XX-ZZ")


def test_answers_carry_the_scope_refs_resolution_tested():
    out = ask(FakePorts(facts_by_person=ontario_worker()), person="p1", employer="e1")
    assert [r["citation"] for r in out.scope_refs] == ["ESA 2000, s. 3(1)"]


def test_topic_without_a_cell_is_refused_without_retrieval():
    # DESIGN 5.18 rule 3 replaces the earlier behaviour (an answer ranked without a pin)
    out = ask(FakePorts(topic="overtime_weekly", cells={}), jurisdiction="CA-ON")
    assert (out.status, out.reason_code) == ("refusal", "NO_SUPPORT")
    assert [s for s in out.trace if s["step"] == "topic"][0]["cell_status"] is None
    assert "retrieve" not in [s["step"] for s in out.trace]


def test_person_without_employer_or_with_both_facts_and_override_is_an_input_error():
    import pytest
    with pytest.raises(ValueError, match="employer"):
        ask(FakePorts(facts_by_person=ontario_worker()), person="p1")
    with pytest.raises(ValueError, match="not both"):
        ask(FakePorts(facts_by_person=ontario_worker()), person="p1", employer="e1", jurisdiction="CA-ON")


def test_person_with_no_employment_records_is_an_input_error():
    import pytest
    with pytest.raises(ValueError, match="no employment"):
        ask(FakePorts(facts_by_person={("p9", "e9"): Facts((), (), ())}), person="p9", employer="e9")


def test_resolve_trace_shows_scope_citations():
    out = ask(FakePorts(facts_by_person=ontario_worker()), person="p1", employer="e1")
    assert out.trace[0]["scope"] == ["ESA 2000, s. 3(1)"]


def test_employer_without_person_is_an_input_error():
    import pytest
    with pytest.raises(ValueError, match="together"):
        ask(FakePorts(facts_by_person=ontario_worker()), employer="e1")


OTHER = Retrieved("on-esa-2000:s22(7)", "ESA 2000, s. 22(7)", "Time off in lieu.", 9.0)
SECTIONS[OTHER.section_id] = SectionRef(OTHER.section_id, "CA-ON", date(2026, 1, 1), None)


def test_a_question_in_no_topic_is_no_support_before_retrieval():
    """Review B2 (#38), DESIGN 5.5: answers come only for topics with cells."""
    out = ask(FakePorts(topic=None), jurisdiction="CA-ON")
    assert (out.status, out.reason_code, out.citations) == ("refusal", "NO_SUPPORT", [])
    assert "retrieve" not in [step["step"] for step in out.trace]


def test_a_confirmed_cells_sections_are_quoted_first():
    ports = FakePorts(hits=[OTHER, S22], pinned=[S22], cells={("overtime_weekly", "CA-ON"): "confirmed"})
    out = ask(ports, jurisdiction="CA-ON")
    assert [c["section_id"] for c in out.citations] == ["on-esa-2000:s22(1)", "on-esa-2000:s22(7)"]
    retrieve = [step for step in out.trace if step["step"] == "retrieve"][0]
    assert retrieve["pinned"] == ["on-esa-2000:s22(1)"]


def test_a_cell_that_is_not_read_is_refused_like_a_missing_cell():
    """DESIGN 5.18 rule 3 (verifier of #116): a needs_read cell has no read sections, so ranking
    alone would answer it; it is refused as a missing cell is, with nothing retrieved."""
    ports = FakePorts(hits=[OTHER, S22], pinned=[S22], cells={("overtime_weekly", "CA-ON"): "needs_read"})
    out = ask(ports, jurisdiction="CA-ON")
    assert (out.status, out.reason_code, out.citations) == ("refusal", "NO_SUPPORT", [])
    assert "retrieve" not in [s["step"] for s in out.trace]


def test_a_confirmed_cell_does_not_answer_when_retrieval_found_no_support():
    """DESIGN 5.5: the pin orders supported answers; it is not support itself."""
    ports = FakePorts(hits=[], pinned=[S22], cells={("overtime_weekly", "CA-ON"): "confirmed"})
    out = ask(ports, jurisdiction="CA-ON")
    assert (out.status, out.reason_code, out.citations) == ("refusal", "NO_SUPPORT", [])
