"""Loader: statute fixtures and seed CSVs into the schema (DESIGN 3, D10)."""
from pathlib import Path

import pytest

from jurisengine.load import LoadError, load_all, load_fixtures, load_seed

pytestmark = pytest.mark.db

FIXTURE = Path(__file__).parent / "fixtures" / "sample_act.txt"


def count(conn, sql):
    return conn.execute(sql).fetchone()[0]


def test_fixture_loads_instrument_sections_and_text(conn):
    load_fixtures(conn, [FIXTURE])
    assert conn.execute("SELECT ingest_status, scope_rule FROM instrument").fetchone() == (
        "ingested", "work_location")
    assert count(conn, "SELECT count(*) FROM section") == 20
    # s2 and s3 hold their wording in subsections only: no text row (DESIGN 3.4, #16).
    assert count(conn, "SELECT count(*) FROM section_text WHERE lang = 'en'") == 18
    assert count(conn, "SELECT count(*) FROM section_text"
                       " WHERE section_id IN ('test-act:s2', 'test-act:s3')") == 0
    assert conn.execute(
        "SELECT parent_id, citation, heading FROM section WHERE id = 'test-act:s2(2)(a)'"
    ).fetchone() == ("test-act:s2(2)", "SWHA, s. 2(2)(a)", "PART I HOURS")


def write(dir_, name, text):
    (dir_ / f"{name}.csv").write_text(text, encoding="utf-8")


def seed_dir(tmp_path):
    d = tmp_path / "seed"
    d.mkdir()
    write(d, "topic_cell", "topic,jurisdiction,status\novertime,CA-ON,confirmed\n")
    write(d, "topic_cell_section", "topic,jurisdiction,section_id\novertime,CA-ON,test-act:s2(1)\n")
    write(d, "person", "id\np1\n")
    write(d, "employer", "id\nm1\n")
    write(d, "location", "id,jurisdiction,exists_from,exists_to\nl1,CA-ON,2019-01-01,\n")
    write(d, "employment_event",
          "id,person_id,employer_id,location_id,kind,federal_work,hired_in,effective_from,effective_to\n"
          "e1,p1,m1,l1,hire,false,CA-ON,2020-01-01,\n")
    return d


def test_seed_loads_in_foreign_key_order(conn, tmp_path):
    load_fixtures(conn, [FIXTURE])
    load_seed(conn, seed_dir(tmp_path))
    assert count(conn, "SELECT count(*) FROM topic_cell_section") == 1
    assert conn.execute("SELECT federal_work, effective_to FROM employment_event").fetchone() == (
        False, None)


def test_unknown_seed_file_is_rejected(conn, tmp_path):
    d = seed_dir(tmp_path)
    write(d, "persons", "id\np2\n")
    with pytest.raises(LoadError, match="persons.csv"):
        load_seed(conn, d)


def test_unknown_column_is_rejected(conn, tmp_path):
    d = seed_dir(tmp_path)
    write(d, "person", "id,nickname\np1,pat\n")
    with pytest.raises(LoadError, match="person.csv: unknown column nickname"):
        load_seed(conn, d)


def test_load_all_rolls_back_as_a_whole(conn, tmp_path):
    d = seed_dir(tmp_path)
    write(d, "location", "id,jurisdiction,exists_from,exists_to\nl1,CA-XX,2019-01-01,\n")
    import psycopg.errors
    with pytest.raises(psycopg.errors.ForeignKeyViolation, match="location"):
        load_all(conn, [FIXTURE], d)
    assert count(conn, "SELECT count(*) FROM instrument") == 0


def test_seed_header_with_a_byte_order_mark_is_read(conn, tmp_path):
    load_fixtures(conn, [FIXTURE])
    d = seed_dir(tmp_path)
    (d / "person.csv").write_text("\ufeffid\np1\n", encoding="utf-8")
    load_seed(conn, d)
    assert count(conn, "SELECT count(*) FROM person") == 1
