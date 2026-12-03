"""In-memory Ports adapter (DESIGN D9): D1 filter, term-overlap ranking, seed facts."""
from datetime import date
from pathlib import Path

from jurisengine.service.memory_ports import MemoryPorts
from jurisengine.service.retrieval import score, terms

FIXTURE = """@instrument on-test
@jurisdiction CA-ON
@title Test Act
@short_cite TA
@kind statute
@consolidation_date 2026-11-09
@in_force_from 2026-01-01
@source_url https://example.org/on
@licence test
@read_date 2026-11-12
@read_method test
@scope_rule work_location
@scope_citation TA, s. 3(1)
@scope_url https://example.org/on#s3
# Overtime threshold
22 (1) An employer shall pay overtime pay for each hour of work in excess of 44 hours in each work week.
# Vacation
33 (1) An employer shall give an employee a vacation of two weeks.
"""
SEED = {
    "instrument.csv": "id,jurisdiction,title,short_cite,kind,consolidation_date,source_url,licence,ingest_status,read_date,read_method,scope_rule,scope_citation,scope_url\n"
                      "qc-test,CA-QC,QC Act,QA,statute,2026-10-15,https://qc,none,not_licensed,2026-11-12,read,qc_als_s2,\"QA, s. 2\",https://qc#s2\n",
    # DESIGN 5.18: a topic with no cell is never answered, so the fixture's two topics have cells
    "topic_cell.csv": "topic,jurisdiction,status\novertime_daily,CA-ON,not_applicable\n"
                      "overtime_weekly,CA-ON,confirmed\nvacation,CA-ON,confirmed\n",
    "topic_cell_section.csv": "topic,jurisdiction,section_id\novertime_weekly,CA-ON,on-test:s22(1)\n"
                              "vacation,CA-ON,on-test:s33(1)\n",
    "location.csv": "id,jurisdiction,exists_from,exists_to\nl1,CA-ON,2025-01-01,\n",
    "employment_event.csv": "id,person_id,employer_id,location_id,kind,federal_work,hired_in,effective_from,effective_to\n"
                            "ev1,p1,e1,l1,hire,false,CA-ON,2025-01-01,\n",
    "person_residence.csv": "person_id,jurisdiction,kind,effective_from,effective_to\np1,CA-ON,residence,2025-01-01,\n",
    "employer_presence.csv": "employer_id,jurisdiction,kind,effective_from,effective_to\ne1,CA-ON,head_office,2025-01-01,\n",
}
AS_OF = date(2026, 11, 12)


def ports(tmp_path: Path, extra: dict | None = None) -> MemoryPorts:
    fixture = tmp_path / "on-test.txt"
    fixture.write_text(FIXTURE, encoding="utf-8")
    seed = tmp_path / "seed"
    seed.mkdir()
    for name, body in {**SEED, **(extra or {})}.items():
        (seed / name).write_text(body, encoding="utf-8")
    return MemoryPorts.from_files([fixture], seed, "en")


def test_terms_drop_stopwords_and_plurals():
    assert terms("How many hours of overtime pay?") == {"hour", "overtime", "pay"}


def test_score_counts_shared_terms():
    assert score({"overtime", "hour"}, "overtime pay for each hour") == 2


def test_retrieve_ranks_the_overtime_subsection_first(tmp_path):
    hits = ports(tmp_path).retrieve("How many hours of overtime pay am I owed?", "CA-ON", AS_OF)
    assert hits[0].section_id == "on-test:s22(1)"
    assert hits[0].citation == "TA, s. 22(1)"


def test_retrieve_filters_by_jurisdiction_and_in_force_date(tmp_path):
    p = ports(tmp_path)
    assert p.retrieve("overtime pay hours", "CA-BC", AS_OF) == []
    assert p.retrieve("overtime pay hours", "CA-ON", date(2025, 6, 1)) == []
    assert p.exists_out_of_force("overtime pay hours", "CA-ON", date(2025, 6, 1)) is True


def test_unrelated_question_retrieves_nothing(tmp_path):
    assert ports(tmp_path).retrieve("What is the speed limit?", "CA-ON", AS_OF) == []


def test_instruments_combine_fixtures_and_seed_rows(tmp_path):
    p = ports(tmp_path)
    assert [(i.id, i.ingest_status) for i in p.instruments("CA-ON")] == [("on-test", "ingested")]
    assert [(i.id, i.ingest_status) for i in p.instruments("CA-QC")] == [("qc-test", "not_licensed")]
    assert [i.scope_citation for i in p.instruments_for_rules(("qc_als_s2",))] == ["QA, s. 2"]


def test_facts_cell_status_lookup_and_topic(tmp_path):
    p = ports(tmp_path)
    facts = p.facts("p1", "e1")
    assert facts.employments[0].location_jurisdiction == "CA-ON"
    assert p.cell_status("overtime_daily", "CA-ON") == "not_applicable"
    assert p.lookup("on-test:s22(1)").jurisdiction == "CA-ON"
    assert p.classify("Do I get overtime after 8 hours in a day?") == "overtime_daily"


def test_bm25_ranks_a_short_focused_provision_above_a_long_definitions_list():
    from jurisengine.service.retrieval import Bm25
    docs = {
        "defs": "In this Act, overtime means hours of work, wage means pay, employee means a person who "
                "works for wages, employer means a person, week means seven days, holiday means a day, "
                "vacation means time off, notice means notice in writing, pay means wages",
        "s22": "Overtime threshold. An employer shall pay overtime pay for each hour of work in excess of 44 hours in each work week.",
        "s33": "Vacation. An employer shall give an employee a vacation of two weeks.",
    }
    ranked = Bm25(docs).rank(terms("How many hours of overtime pay am I owed for my work week?"))
    assert [doc_id for doc_id, _ in ranked][:1] == ["s22"]



def test_quoted_text_is_the_provision_without_its_heading(tmp_path):
    hit = ports(tmp_path).retrieve("How many hours of overtime pay am I owed?", "CA-ON", AS_OF)[0]
    assert hit.text == "An employer shall pay overtime pay for each hour of work in excess of 44 hours in each work week."


def test_missing_fixtures_or_seed_is_an_error(tmp_path):
    import pytest
    with pytest.raises(FileNotFoundError):
        MemoryPorts.from_files([], tmp_path, "en")
    fixture = tmp_path / "on-test.txt"
    fixture.write_text(FIXTURE, encoding="utf-8")
    with pytest.raises(FileNotFoundError):
        MemoryPorts.from_files([fixture], tmp_path / "missing", "en")


def test_ranking_ignores_provisions_outside_the_d1_filter(tmp_path):
    p = ports(tmp_path)
    before = p.retrieve("overtime pay hours", "CA-ON", AS_OF)
    p._sections.append(type(p._sections[0])(
        type(p._sections[0].ref)("on-test:s99", "CA-ON", date(2030, 1, 1), None), "TA, s. 99",
        "overtime overtime overtime pay pay", "future"))
    p._indexes = {}
    after = p.retrieve("overtime pay hours", "CA-ON", AS_OF)
    assert [(h.section_id, h.score) for h in after] == [(h.section_id, h.score) for h in before]


def test_employment_event_naming_an_unknown_location_is_an_input_error(tmp_path):
    import pytest
    p = ports(tmp_path)
    p._tables["employment_event"].append({"id": "ev9", "person_id": "p1", "employer_id": "e1",
                                          "location_id": "l-missing", "kind": "transfer", "federal_work": "false",
                                          "hired_in": "", "effective_from": "2026-01-01", "effective_to": ""})
    with pytest.raises(ValueError, match="l-missing"):
        p.facts("p1", "e1")
    p._tables["employment_event"].append({**p._tables["employment_event"][-1], "person_id": "p2"})
    p._tables["employment_event"].pop(-2)
    assert p.facts("p1", "e1").employments  # another person's bad row does not block p1


def test_cell_sections_are_the_confirmed_cells_in_force_sections(tmp_path):
    seed_extra = {"topic_cell.csv": "topic,jurisdiction,status\novertime_weekly,CA-ON,confirmed\n",
                  "topic_cell_section.csv": "topic,jurisdiction,section_id\novertime_weekly,CA-ON,on-test:s22(1)\n"}
    p = ports(tmp_path, seed_extra)
    assert [h.section_id for h in p.cell_sections("overtime_weekly", "CA-ON", AS_OF)] == ["on-test:s22(1)"]
    assert p.cell_sections("overtime_weekly", "CA-ON", date(2025, 6, 1)) == []
    assert p.cell_sections("vacation", "CA-ON", AS_OF) == []
