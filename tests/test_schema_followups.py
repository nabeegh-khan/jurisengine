"""Schema and loader rules from issue #16 (DESIGN 3.3, 3.4)."""
from pathlib import Path

import pytest

from jurisengine.load import LoadError, load_fixtures, load_seed
from test_schema import _errors, _instrument, _refused, _section

pytestmark = pytest.mark.db


def test_section_text_cannot_be_empty(conn):
    _instrument(conn)
    _section(conn, "t-on:s1")
    _refused(conn, _errors().CheckViolation,
             "INSERT INTO section_text (section_id, lang, text) VALUES ('t-on:s1', 'en', '')")


@pytest.mark.parametrize("column,value", [("level", "subsection"), ("parent_id", "t-on:s1"),
                                          ("id", "t-on:s9")])
def test_section_structure_cannot_change_after_insert(conn, column, value):
    _instrument(conn)
    _section(conn, "t-on:s1")
    _section(conn, "t-on:s2")
    _refused(conn, _errors().RaiseException,
             f"UPDATE section SET {column} = %s WHERE id = 't-on:s2'", (value,))


def test_parent_level_cannot_change_under_its_children(conn):
    # The case the trigger exists for: main accepted this and left s1(1)(a) under a clause.
    _instrument(conn)
    _section(conn, "t-on:s1")
    _section(conn, "t-on:s1(1)", parent="t-on:s1", level="subsection")
    _section(conn, "t-on:s1(1)(a)", parent="t-on:s1(1)", level="clause")
    with pytest.raises(_errors().RaiseException, match="cannot change after insert"):
        with conn.transaction():
            conn.execute("UPDATE section SET level = 'clause' WHERE id = 't-on:s1(1)'")


def test_a_no_op_update_of_a_frozen_column_is_allowed(conn):
    _instrument(conn)
    _section(conn, "t-on:s1")
    conn.execute("UPDATE section SET level = level WHERE id = 't-on:s1'")


def test_other_section_columns_can_change(conn):
    _instrument(conn)
    _section(conn, "t-on:s1")
    conn.execute("UPDATE section SET in_force_to = '2030-01-01' WHERE id = 't-on:s1'")


def test_provision_with_text_only_in_children_gets_no_text_row(conn, tmp_path):
    from test_parser import _header
    fixture = tmp_path / "x.txt"
    fixture.write_text(_header().replace("CA-QC", "CA-ON") + "1 (1) One.\n(2) Two.\n", encoding="utf-8")
    assert load_fixtures(conn, [fixture]) == 3
    rows = conn.execute("SELECT section_id FROM section_text ORDER BY section_id").fetchall()
    assert [r[0] for r in rows] == ["x-act:s1(1)", "x-act:s1(2)"]


@pytest.mark.parametrize("header", ["", "id,id"])
def test_seed_file_with_empty_or_repeated_header_is_a_load_error(conn, tmp_path, header):
    d = tmp_path / "seed"
    d.mkdir()
    (d / "person.csv").write_text(header + ("\n" if header else ""), encoding="utf-8")
    with pytest.raises(LoadError, match="person.csv"):
        load_seed(conn, d)


def test_federal_status_may_be_unknown(conn):
    # Review #38 B5: null means the record does not say (DESIGN 3.1).
    conn.execute("INSERT INTO person (id) VALUES ('p1')")
    conn.execute("INSERT INTO employer (id) VALUES ('m1')")
    conn.execute("INSERT INTO location (id, jurisdiction, exists_from) VALUES ('l1', 'CA-ON', '2019-01-01')")
    conn.execute("INSERT INTO employment_event (id, person_id, employer_id, location_id, kind,"
                 " federal_work, hired_in, effective_from) VALUES ('e1', 'p1', 'm1', 'l1', 'hire',"
                 " NULL, 'CA-ON', '2020-01-01')")
    assert conn.execute("SELECT federal_work FROM employment_event").fetchone() == (None,)


def _unknown_event(conn):
    conn.execute("INSERT INTO person (id) VALUES ('p1')")
    conn.execute("INSERT INTO employer (id) VALUES ('m1')")
    conn.execute("INSERT INTO location (id, jurisdiction, exists_from) VALUES ('l1', 'CA-ON', '2019-01-01')")
    conn.execute("INSERT INTO employment_event (id, person_id, employer_id, location_id, kind,"
                 " federal_work, hired_in, effective_from) VALUES ('e1', 'p1', 'm1', 'l1', 'hire',"
                 " NULL, 'CA-ON', '2020-01-01')")


def test_an_unknown_federal_flag_can_be_filled_in_once(conn):
    # Review #38 B5: the refusal asks for the fact; the record must be able to take it.
    _unknown_event(conn)
    conn.execute("UPDATE employment_event SET federal_work = true WHERE id = 'e1'")
    assert conn.execute("SELECT federal_work FROM employment_event").fetchone() == (True,)
    _refused(conn, _errors().RaiseException,
             "UPDATE employment_event SET federal_work = false WHERE id = 'e1'")


def test_a_known_federal_flag_cannot_change(conn):
    _unknown_event(conn)
    conn.execute("UPDATE employment_event SET federal_work = false WHERE id = 'e1'")
    _refused(conn, _errors().RaiseException,
             "UPDATE employment_event SET federal_work = NULL WHERE id = 'e1'")


def test_filling_the_flag_cannot_carry_another_change(conn):
    _unknown_event(conn)
    _refused(conn, _errors().RaiseException,
             "UPDATE employment_event SET federal_work = true, hired_in = 'CA-BC' WHERE id = 'e1'")


def test_closing_the_interval_still_works(conn):
    _unknown_event(conn)
    conn.execute("UPDATE employment_event SET effective_to = '2021-01-01' WHERE id = 'e1'")
    assert conn.execute("SELECT effective_to FROM employment_event").fetchone()[0].isoformat() == "2021-01-01"


def test_both_fills_in_one_update(conn):
    _unknown_event(conn)
    conn.execute("UPDATE employment_event SET effective_to = '2021-01-01', federal_work = true WHERE id = 'e1'")
    row = conn.execute("SELECT effective_to, federal_work FROM employment_event").fetchone()
    assert (row[0].isoformat(), row[1]) == ("2021-01-01", True)


def test_a_no_op_update_is_allowed(conn):
    _unknown_event(conn)
    conn.execute("UPDATE employment_event SET federal_work = federal_work WHERE id = 'e1'")

