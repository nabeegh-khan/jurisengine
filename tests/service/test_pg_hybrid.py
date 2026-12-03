"""The Postgres dense ranking (DESIGN 5.33): the column is vector(1536), and the dense query keeps
the D1 filter in its WHERE, so a foreign or out-of-force section with exactly the query's vector is
never a candidate; ties by section ID; the support rule applies."""
from datetime import date

import pytest

from jurisengine.service.pg_ports import PgPorts

pytestmark = pytest.mark.db

AS_OF = date(2026, 11, 12)
DIM = 1536
QUESTION = "What overtime pay after forty four hours in a work week?"


def _unit(i):
    v = [0.0] * DIM
    v[i] = 1.0
    return v


def _literal(v):
    return "[" + ",".join(repr(x) for x in v) + "]"


def _instrument(conn, iid, jur):
    conn.execute(
        "INSERT INTO instrument (id, jurisdiction, title, short_cite, kind, consolidation_date, source_url,"
        " licence, ingest_status, read_date, read_method, scope_rule, scope_citation, scope_url)"
        " VALUES (%s, %s, 'T', 'T', 'statute', '2026-01-01', 'https://example.org', 'none', 'ingested',"
        " '2026-11-12', 'fixture', 'work_location', 'T, s. 1', 'https://example.org#s1')", (iid, jur))


def _row(conn, sid, iid, jur, text, vector, end=None):
    conn.execute("INSERT INTO section (id, instrument_id, jurisdiction, parent_id, level, number, citation,"
                 " in_force_from, in_force_to) VALUES (%s, %s, %s, NULL, 'section', %s, 'T, s. 1',"
                 " '2020-01-01', %s)", (sid, iid, jur, sid.split(":s")[1], end))
    conn.execute("INSERT INTO section_text VALUES (%s, 'en', %s, %s::vector)",
                 (sid, text, None if vector is None else _literal(vector)))


@pytest.fixture
def ports(conn):
    _instrument(conn, "t-on", "CA-ON")
    _instrument(conn, "t-bc", "CA-BC")
    _row(conn, "t-on:s1", "t-on", "CA-ON", "Overtime pay after forty four hours in a work week", _unit(1))
    _row(conn, "t-on:s2", "t-on", "CA-ON", "Overtime hours agreement for a work week", [0.9] + [0.1] + [0.0] * (DIM - 2))
    _row(conn, "t-on:s3", "t-on", "CA-ON", "Vacation pay and holiday entitlement", _unit(0))
    _row(conn, "t-on:s4", "t-on", "CA-ON", "Overtime pay forty four hours work week", _unit(0), end="2021-01-01")
    _row(conn, "t-on:s5", "t-on", "CA-ON", "Overtime pay forty four hours work week, no vector", None)
    _row(conn, "t-bc:s1", "t-bc", "CA-BC", "Overtime pay forty four hours work week", _unit(0))
    return PgPorts(conn, "en")


def test_the_embedding_column_has_the_chosen_dimension(conn):
    typ = conn.execute("SELECT format_type(atttypid, atttypmod) FROM pg_attribute"
                       " WHERE attrelid = 'section_text'::regclass AND attname = 'embedding'").fetchone()[0]
    assert typ == "vector(1536)"


def test_a_foreign_or_out_of_force_section_with_the_querys_own_vector_is_never_a_candidate(ports):
    hits = ports.dense(QUESTION, _unit(0), "CA-ON", AS_OF)
    # t-on:s3 is nearest but unsupported; t-on:s5 has no vector; t-on:s4 and t-bc:s1 are filtered out
    assert [h.section_id for h in hits] == ["t-on:s2", "t-on:s1"]


def test_has_vectors_is_per_jurisdiction(ports):
    assert ports.has_vectors("CA-ON") and ports.has_vectors("CA-BC") and not ports.has_vectors("CA-AB")


def test_equal_distances_are_ordered_by_section_id(conn, ports):
    conn.execute("UPDATE section_text SET embedding = %s::vector WHERE section_id IN ('t-on:s1', 't-on:s2')",
                 (_literal(_unit(1)),))
    assert [h.section_id for h in ports.dense(QUESTION, _unit(1), "CA-ON", AS_OF)] == ["t-on:s1", "t-on:s2"]
