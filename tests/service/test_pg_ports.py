"""Postgres adapter (DESIGN 5.4): agrees with the in-memory adapter on the same
files, keeps the D1 filter inside SQL, and finds out-of-force provisions."""
from collections import Counter
from datetime import date
from pathlib import Path

import pytest

from jurisengine.load import load_all
from jurisengine.service.memory_ports import MemoryPorts
from jurisengine.service.pg_ports import PgPorts

pytestmark = pytest.mark.db

AS_OF = date(2026, 11, 12)
HEADER = """@jurisdiction {jur}
@title {title}
@short_cite {cite}
@kind statute
@consolidation_date 2026-11-09
@in_force_from 2026-01-01
@source_url https://example.org/{iid}
@licence test
@read_date 2026-11-12
@read_method test
@scope_rule {rule}
@scope_citation {cite}, s. 3(1)
@scope_url https://example.org/{iid}#s3
"""
FIXTURES = {
    "on-test.txt": "@instrument on-test\n" + HEADER.format(jur="CA-ON", title="Ontario Test Act", cite="TA",
                                                         iid="on", rule="work_location")
    + "# Overtime threshold\n"
      "22 (1) An employer shall pay overtime pay for each hour of work in excess of 44 hours in each work week.\n"
      "# Vacation\n33 (1) An employer shall give an employee a vacation of two weeks.\n",
    "bc-test.txt": "@instrument bc-test\n" + HEADER.format(jur="CA-BC", title="BC Test Act", cite="BTA",
                                                         iid="bc", rule="sufficient_connection")
    + "# Overtime\n35 (1) An employer must pay overtime wages for each hour of work over 40 hours a week.\n",
}
SEED = {
    "instrument.csv": "id,jurisdiction,title,short_cite,kind,consolidation_date,source_url,licence,ingest_status,"
                      "read_date,read_method,scope_rule,scope_citation,scope_url\n"
                      "qc-test,CA-QC,QC Act,QA,statute,2026-10-15,https://qc,none,not_licensed,2026-11-12,read,"
                      "qc_als_s2,\"QA, s. 2\",https://qc#s2\n",
    "topic_cell.csv": "topic,jurisdiction,status\novertime_daily,CA-ON,not_applicable\novertime_weekly,CA-ON,confirmed\n",
    "topic_cell_section.csv": "topic,jurisdiction,section_id\novertime_weekly,CA-ON,on-test:s33(1)\n"
                              "overtime_weekly,CA-ON,on-test:s22(1)\n",
    "person.csv": "id\np1\np2\n",
    "person_residence.csv": "person_id,jurisdiction,kind,effective_from,effective_to\n"
                            "p1,CA-ON,residence,2025-01-01,\np1,CA-ON,domicile,2025-01-01,\n"
                            "p2,CA-BC,residence,2025-01-01,\np2,CA-BC,domicile,2025-01-01,\n",
    "employer.csv": "id\ne1\n",
    "employer_presence.csv": "employer_id,jurisdiction,kind,effective_from,effective_to\n"
                             "e1,CA-ON,head_office,2025-01-01,\n",
    "location.csv": "id,jurisdiction,exists_from,exists_to\nl1,CA-ON,2025-01-01,\nl2,CA-BC,2025-01-01,\n",
    "employment_event.csv": "id,person_id,employer_id,location_id,kind,federal_work,hired_in,effective_from,"
                            "effective_to\nev1,p1,e1,l1,hire,false,CA-ON,2025-01-01,\n"
                            "ev2,p2,e1,l2,hire,false,CA-BC,2025-01-01,2026-01-01\n"
                            "ev3,p2,e1,l1,transfer,false,,2026-01-01,\n",
}
OVERTIME = "How many hours of overtime pay am I owed in a work week?"


@pytest.fixture
def files(tmp_path) -> tuple[list[Path], Path]:
    corpus, seed = tmp_path / "corpus", tmp_path / "seed"
    corpus.mkdir()
    seed.mkdir()
    for name, body in FIXTURES.items():
        (corpus / name).write_text(body, encoding="utf-8")
    for name, body in SEED.items():
        (seed / name).write_text(body, encoding="utf-8")
    return sorted(corpus.glob("*.txt")), seed


@pytest.fixture
def both(conn, files):
    fixtures, seed = files
    load_all(conn, fixtures, seed)
    return PgPorts(conn, "en"), MemoryPorts.from_files(fixtures, seed, "en")


def test_facts_agree(both):
    pg, memory = both
    def rows(facts):  # row order carries no meaning for the resolver
        return {name: Counter(getattr(facts, name)) for name in ("employments", "residences", "presences")}
    for person in ("p1", "p2"):
        assert rows(pg.facts(person, "e1")) == rows(memory.facts(person, "e1"))
    assert len(pg.facts("p2", "e1").employments) == 2


def test_instruments_and_scope_rules_agree(both):
    pg, memory = both
    for jurisdiction in ("CA-ON", "CA-BC", "CA-QC", "CA"):
        assert pg.instruments(jurisdiction) == memory.instruments(jurisdiction)
    rules = ("work_location", "qc_als_s2")
    assert sorted(pg.instruments_for_rules(rules), key=lambda i: i.id) == \
        sorted(memory.instruments_for_rules(rules), key=lambda i: i.id)


def test_cell_status_and_lookup_agree(both):
    pg, memory = both
    for topic, jurisdiction in (("overtime_daily", "CA-ON"), ("vacation", "CA-BC")):
        assert pg.cell_status(topic, jurisdiction) == memory.cell_status(topic, jurisdiction)
    for section_id in ("on-test:s22(1)", "on-test:s22", "bc-test:s35(1)", "on-test:s99"):
        assert pg.lookup(section_id) == memory.lookup(section_id)


def test_classify_uses_the_same_topic_rules(both):
    pg, memory = both
    assert pg.classify(OVERTIME) == memory.classify(OVERTIME)


def test_retrieval_stays_inside_the_jurisdiction(both):
    pg, _ = both
    on = pg.retrieve(OVERTIME, "CA-ON", AS_OF)
    bc = pg.retrieve(OVERTIME, "CA-BC", AS_OF)
    assert on[0].section_id == "on-test:s22(1)"
    assert {h.section_id.split(":")[0] for h in on} == {"on-test"}
    assert [h.section_id for h in bc] == ["bc-test:s35(1)"]
    assert (on[0].citation, on[0].text.startswith("An employer shall pay overtime")) == ("TA, s. 22(1)", True)


def test_retrieval_needs_two_shared_content_words(both):
    pg, memory = both
    assert pg.retrieve("vacation", "CA-ON", AS_OF) == memory.retrieve("vacation", "CA-ON", AS_OF) == []


def test_before_commencement_nothing_is_retrieved_but_out_of_force_is_found(both):
    pg, _ = both
    before = date(2025, 6, 1)
    assert pg.retrieve(OVERTIME, "CA-ON", before) == []
    assert pg.exists_out_of_force(OVERTIME, "CA-ON", before) is True
    assert pg.exists_out_of_force(OVERTIME, "CA-ON", AS_OF) is False


def test_operator_characters_in_a_question_are_stripped_before_the_query(both):
    pg, _ = both
    assert pg.retrieve("overtime & | ! ( -hours 'work' week", "CA-ON", AS_OF)[0].section_id == "on-test:s22(1)"


def test_a_section_with_no_text_of_its_own_is_never_retrieved(both):
    """s22 has only a heading; its words live in s22(1). Both adapters skip it."""
    pg, memory = both
    question = "overtime threshold"  # two words, both only in the heading of s22 and s22(1)
    assert [h.section_id for h in pg.retrieve(question, "CA-ON", AS_OF)] == [h.section_id for h in memory.retrieve(question, "CA-ON", AS_OF)] == ["on-test:s22(1)"]


def test_a_supported_provision_below_many_one_word_matches_is_still_retrieved(conn, tmp_path):
    """DESIGN 5.4: no row cap before the support rule. Sixty short provisions share one word
    with the question and outrank the one long provision that shares two; a cap of 50 rows
    would drop it and turn the answer into NO_SUPPORT."""
    corpus, seed = tmp_path / "corpus", tmp_path / "seed"
    corpus.mkdir()
    seed.mkdir()
    lines = [f"{n} (1) Overtime overtime overtime." for n in range(1, 61)]
    filler = " ".join(["the employer keeps records of wages and hours for each pay period"] * 6)
    lines.append(f"61 (1) {filler} and vacation pay is owed for overtime.")
    (corpus / "on-test.txt").write_text(
        "@instrument on-test\n" + HEADER.format(jur="CA-ON", title="Ontario Test Act", cite="TA",
                                                iid="on", rule="work_location") + "\n".join(lines) + "\n",
        encoding="utf-8")
    (seed / "person.csv").write_text("id\n", encoding="utf-8")
    load_all(conn, sorted(corpus.glob("*.txt")), seed)
    hits = PgPorts(conn, "en").retrieve("overtime vacation", "CA-ON", AS_OF)
    assert [h.section_id for h in hits] == ["on-test:s61(1)"]


def test_cell_sections_agree(both):
    """DESIGN 5.5: both adapters pin the same cell sections, in force only."""
    pg, memory = both
    for as_of in (AS_OF, date(2025, 6, 1)):
        assert pg.cell_sections("overtime_weekly", "CA-ON", as_of) == \
            memory.cell_sections("overtime_weekly", "CA-ON", as_of)
    assert [h.section_id for h in pg.cell_sections("overtime_weekly", "CA-ON", AS_OF)] == \
        ["on-test:s22(1)", "on-test:s33(1)"]  # section ID order, not the order the rows were loaded


def test_section_hit_agrees_for_a_container_section_a_subsection_and_an_absent_one(both):
    # DESIGN 5.29, blind pass 3 on #174: memory derives a container section's citation from a
    # descendant's, Postgres reads the row's own; both must give the same hit
    pg, memory = both
    for section_id in ("on-test:s22", "on-test:s22(1)", "bc-test:s35", "on-test:s99"):
        assert pg.section_hit(section_id, AS_OF) == memory.section_hit(section_id, AS_OF), section_id
    before = date(2020, 1, 1)  # before the fixtures' in-force date: neither adapter gives a hit
    assert pg.section_hit("on-test:s22", before) is None and memory.section_hit("on-test:s22", before) is None
