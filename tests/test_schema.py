"""What the database itself refuses (DESIGN 3.3). Each test names one invariant."""
from datetime import date

import pytest

pytestmark = pytest.mark.db

TABLES = {
    "jurisdiction", "instrument", "section", "section_text", "reason_code", "scope_rule",
    "topic_cell", "topic_cell_section", "question", "question_section", "question_scope",
    "error_case", "employer", "employer_presence", "person", "person_residence",
    "location", "employment_event", "answer_trace",
}


def _errors():
    import psycopg.errors as e
    return e


def _instrument(conn, iid="t-on", jur="CA-ON", status="ingested", rule="work_location"):
    conn.execute(
        "INSERT INTO instrument (id, jurisdiction, title, short_cite, kind,"
        " consolidation_date, source_url, licence, ingest_status, read_date, read_method,"
        " scope_rule, scope_citation, scope_url)"
        " VALUES (%s, %s, 'T', 'T', 'statute', '2026-01-01', 'https://example.org',"
        " 'none', %s, '2026-11-12', 'fixture', %s, 'T, s. 1', 'https://example.org#s1')",
        (iid, jur, status, rule))


def _number(sid):
    path = sid.partition(":")[2]
    return path.rsplit("(", 1)[1].rstrip(")") if "(" in path else path[1:]


def _section(conn, sid, iid="t-on", jur="CA-ON", parent=None, level="section",
             start="2020-01-01", end=None, number=None):
    conn.execute(
        "INSERT INTO section (id, instrument_id, jurisdiction, parent_id, level,"
        " number, citation, in_force_from, in_force_to)"
        " VALUES (%s, %s, %s, %s, %s, %s, 'T, s. 1', %s, %s)",
        (sid, iid, jur, parent, level, number or _number(sid), start, end))


def _refused(conn, error, sql, params=()):
    with pytest.raises(error):
        with conn.transaction():
            conn.execute(sql, params)


def test_all_tables_exist(conn):
    rows = conn.execute(
        "SELECT table_name FROM information_schema.tables"
        " WHERE table_schema = current_schema()").fetchall()
    assert TABLES <= {r[0] for r in rows}


def test_reference_data_is_seeded(conn):
    jur = {r[0] for r in conn.execute("SELECT code FROM jurisdiction")}
    codes = {r[0] for r in conn.execute("SELECT code FROM reason_code")}
    assert jur == {"CA", "CA-NL", "CA-PE", "CA-NS", "CA-NB", "CA-QC", "CA-ON", "CA-MB", "CA-SK", "CA-AB", "CA-BC", "CA-YT", "CA-NT", "CA-NU"}  # all 14 (DESIGN 3.1)
    assert codes == {"NO_SUPPORT", "NOT_APPLICABLE", "NOT_IN_FORCE",
                     "CITATION_INVALID", "JURISDICTION_UNRESOLVED", "NOT_COVERED",
                     "OUTSIDE_CONSOLIDATION"}


def test_scope_rules_are_seeded(conn):
    codes = {r[0] for r in conn.execute("SELECT code FROM scope_rule")}
    assert codes == {"work_location", "federal_work", "qc_als_s2", "sufficient_connection",
                     "place_of_work_ab", "place_of_work_nb"}  # Alberta, New Brunswick: seeded prototype rules (DESIGN 3.1)


def test_instrument_scope_rule_must_be_a_known_code(conn):
    with pytest.raises(_errors().ForeignKeyViolation):
        with conn.transaction():
            _instrument(conn, rule="anywhere")


def test_section_heading_is_optional(conn):
    _instrument(conn)
    _section(conn, "t-on:s1")
    conn.execute("UPDATE section SET heading = 'PART I' WHERE id = 't-on:s1'")
    assert conn.execute("SELECT heading FROM section").fetchone()[0] == "PART I"


def test_ingest_status_is_a_closed_set(conn):
    with pytest.raises(_errors().CheckViolation):
        with conn.transaction():
            _instrument(conn, status="pending")


def test_section_jurisdiction_must_match_its_instrument(conn):
    _instrument(conn)
    _refused(conn, _errors().ForeignKeyViolation,
             "INSERT INTO section (id, instrument_id, jurisdiction, level, number,"
             " citation, in_force_from) VALUES ('t-on:s1', 't-on', 'CA-QC', 'section',"
             " '1', 'T, s. 1', '2020-01-01')")


def test_only_sections_have_no_parent(conn):
    _instrument(conn)
    _refused(conn, _errors().CheckViolation,
             "INSERT INTO section (id, instrument_id, jurisdiction, level, number,"
             " citation, in_force_from) VALUES ('t-on:s1', 't-on', 'CA-ON',"
             " 'subsection', '1', 'T, s. 1', '2020-01-01')")


def test_in_force_to_must_follow_in_force_from(conn):
    _instrument(conn)
    with pytest.raises(_errors().CheckViolation):
        with conn.transaction():
            _section(conn, "t-on:s1", start="2020-01-01", end="2020-01-01")


def test_in_force_on_respects_both_ends(conn):
    sql = "SELECT in_force_on(%s::date, %s::date, %s::date)"
    assert conn.execute(sql, ("2020-01-01", None, "2026-11-12")).fetchone()[0]
    assert not conn.execute(sql, ("2020-01-01", "2025-01-01", "2026-11-12")).fetchone()[0]
    assert conn.execute(sql, ("2020-01-01", "2025-01-01", "2024-12-31")).fetchone()[0]
    assert not conn.execute(sql, ("2027-01-01", None, "2026-11-12")).fetchone()[0]


def test_topic_cell_cannot_cite_another_jurisdictions_section(conn):
    _instrument(conn)
    _section(conn, "t-on:s1")
    conn.execute("INSERT INTO topic_cell VALUES ('overtime', 'CA-QC', 'confirmed')")
    _refused(conn, _errors().ForeignKeyViolation,
             "INSERT INTO topic_cell_section VALUES ('overtime', 'CA-QC', 't-on:s1')")


def test_topic_cell_status_is_a_closed_set(conn):
    _refused(conn, _errors().CheckViolation,
             "INSERT INTO topic_cell VALUES ('overtime', 'CA-ON', 'maybe')")


def _question(conn, expected, reason, qid="q1", jur="CA-ON", person=None, employer=None):
    conn.execute(
        "INSERT INTO question (id, text, lang, tier, person_id, employer_id, jurisdiction,"
        " topic, expected, expected_reason)"
        " VALUES (%s, 'Q?', 'en', 1, %s, %s, %s, 'overtime', %s, %s)",
        (qid, person, employer, jur, expected, reason))


def test_unresolved_question_has_no_jurisdiction_and_names_scopes(conn):
    _person_at(conn)
    _instrument(conn)
    _question(conn, "refusal", "JURISDICTION_UNRESOLVED", jur=None, person="p1", employer="m1")
    conn.execute("INSERT INTO question_scope VALUES ('q1', 't-on')")
    assert conn.execute(
        "SELECT q.jurisdiction, q.person_id, q.employer_id, s.instrument_id"
        " FROM question q JOIN question_scope s ON s.question_id = q.id").fetchall() == [
        (None, "p1", "m1", "t-on")]


def test_only_unresolved_questions_lack_a_jurisdiction(conn):
    with pytest.raises(_errors().CheckViolation):
        with conn.transaction():
            _question(conn, "refusal", "NO_SUPPORT", jur=None)


def test_unresolved_questions_lack_a_jurisdiction(conn):
    _person_at(conn)
    with pytest.raises(_errors().CheckViolation):
        with conn.transaction():
            _question(conn, "refusal", "JURISDICTION_UNRESOLVED", jur="CA-ON",
                      person="p1", employer="m1")


def test_person_and_employer_are_set_together(conn):
    _person_at(conn)
    with pytest.raises(_errors().CheckViolation):
        with conn.transaction():
            _question(conn, "answer", None, person="p1")


@pytest.mark.parametrize("expected,reason", [("refusal", None), ("answer", "NO_SUPPORT")])
def test_reason_is_set_exactly_for_refusals(conn, expected, reason):
    with pytest.raises(_errors().CheckViolation):
        with conn.transaction():
            _question(conn, expected, reason)


def test_reason_must_be_a_known_code(conn):
    with pytest.raises(_errors().ForeignKeyViolation):
        with conn.transaction():
            _question(conn, "refusal", "BECAUSE")


def test_question_cannot_expect_another_jurisdictions_section(conn):
    _instrument(conn)
    _section(conn, "t-on:s1")
    _question(conn, "answer", None, jur="CA-QC")
    _refused(conn, _errors().ForeignKeyViolation,
             "INSERT INTO question_section VALUES ('q1', 'CA-QC', 't-on:s1')")


def test_question_section_jurisdiction_must_match_its_question(conn):
    _instrument(conn)
    _section(conn, "t-on:s1")
    _question(conn, "answer", None, jur="CA-QC")
    _refused(conn, _errors().ForeignKeyViolation,
             "INSERT INTO question_section VALUES ('q1', 'CA-ON', 't-on:s1')")


def _person_at(conn, loc_jur="CA-ON"):
    conn.execute("INSERT INTO person (id) VALUES ('p1')")
    conn.execute("INSERT INTO employer (id) VALUES ('m1')")
    for lid in ("l1", "l2"):
        conn.execute("INSERT INTO location (id, jurisdiction, exists_from)"
                     " VALUES (%s, %s, '2019-01-01')", (lid, loc_jur))


def _event(conn, eid, start, end, kind="hire", location="l1", hired_in="auto"):
    conn.execute(
        "INSERT INTO employment_event (id, person_id, employer_id, location_id, kind,"
        " federal_work, hired_in, effective_from, effective_to)"
        " VALUES (%s, 'p1', 'm1', %s, %s, false, %s, %s, %s)",
        (eid, location, kind, hired_in if hired_in != "auto" else ("CA-ON" if kind == "hire" else None),
         start, end))


def test_employment_intervals_cannot_overlap_at_one_location(conn):
    _person_at(conn)
    _event(conn, "e1", "2020-01-01", "2021-01-01")
    with pytest.raises(_errors().RaiseException):
        with conn.transaction():
            _event(conn, "e2", "2020-06-01", None, kind="transfer")


def test_adjacent_employment_intervals_are_allowed(conn):
    _person_at(conn)
    _event(conn, "e1", "2020-01-01", "2021-01-01")
    _event(conn, "e2", "2021-01-01", None, kind="transfer")


def test_work_at_two_locations_at_once_is_allowed(conn):
    _person_at(conn)
    _event(conn, "e1", "2020-01-01", None)
    _event(conn, "e2", "2020-06-01", None, location="l2")


def test_effective_to_must_follow_effective_from(conn):
    _person_at(conn)
    with pytest.raises(_errors().CheckViolation):
        with conn.transaction():
            _event(conn, "e1", "2020-01-01", "2019-01-01")


def test_an_open_interval_may_be_closed_once(conn):
    _person_at(conn)
    _event(conn, "e1", "2020-01-01", None)
    conn.execute("UPDATE employment_event SET effective_to = '2022-01-01'")
    _refused(conn, _errors().RaiseException,
             "UPDATE employment_event SET effective_to = '2023-01-01'")


@pytest.mark.parametrize("sql", [
    "UPDATE employment_event SET location_id = 'l2'",
    "UPDATE employment_event SET federal_work = true",
    "DELETE FROM employment_event",
])
def test_employment_events_are_otherwise_append_only(conn, sql):
    _person_at(conn)
    _event(conn, "e1", "2020-01-01", None)
    _refused(conn, _errors().RaiseException, sql)


def test_location_existence_interval_is_ordered(conn):
    _refused(conn, _errors().CheckViolation,
             "INSERT INTO location (id, jurisdiction, exists_from, exists_to)"
             " VALUES ('l9', 'CA-ON', '2020-01-01', '2019-01-01')")


def test_residence_intervals_of_one_kind_cannot_overlap(conn):
    _person_at(conn)
    conn.execute("INSERT INTO person_residence VALUES ('p1', 'CA-ON', 'residence', '2020-01-01', NULL)")
    _refused(conn, _errors().RaiseException,
             "INSERT INTO person_residence VALUES ('p1', 'CA-QC', 'residence', '2021-01-01', NULL)")


def test_residence_kind_is_a_closed_set(conn):
    _person_at(conn)
    _refused(conn, _errors().CheckViolation,
             "INSERT INTO person_residence VALUES ('p1', 'CA-ON', 'cottage', '2020-01-01', NULL)")


def test_employer_may_have_offices_in_several_jurisdictions(conn):
    _person_at(conn)
    conn.execute("INSERT INTO employer_presence VALUES ('m1', 'CA-ON', 'head_office', '2020-01-01', NULL)")
    conn.execute("INSERT INTO employer_presence VALUES ('m1', 'CA-QC', 'office', '2020-01-01', NULL)")


def test_employer_presence_kind_is_a_closed_set(conn):
    _person_at(conn)
    _refused(conn, _errors().CheckViolation,
             "INSERT INTO employer_presence VALUES ('m1', 'CA-ON', 'warehouse', '2020-01-01', NULL)")


def test_section_text_stores_an_embedding(conn):
    from pgvector import Vector

    _instrument(conn)
    _section(conn, "t-on:s1")
    vector = [0.1, 0.2, 0.3] * 512  # vector(1536), DESIGN 5.33
    conn.execute("INSERT INTO section_text VALUES ('t-on:s1', 'en', 'Text.', %s)", (Vector(vector),))
    stored = conn.execute("SELECT embedding FROM section_text").fetchone()[0]
    assert stored.to_list() == pytest.approx(vector)


def test_an_embedding_of_another_dimension_is_refused(conn):
    from pgvector import Vector

    _instrument(conn)
    _section(conn, "t-on:s1")
    _refused(conn, _errors().DataException,
             "INSERT INTO section_text VALUES ('t-on:s1', 'en', 'Text.', %s)", (Vector([0.1, 0.2, 0.3]),))


def test_section_text_language_is_a_closed_set(conn):
    _instrument(conn)
    _section(conn, "t-on:s1")
    _refused(conn, _errors().CheckViolation,
             "INSERT INTO section_text (section_id, lang, text) VALUES ('t-on:s1', 'de', 'x')")


def test_section_id_must_start_with_its_instrument(conn):
    _instrument(conn)
    with pytest.raises(_errors().CheckViolation):
        with conn.transaction():
            _section(conn, "other:s1")


def test_dates_are_dates(conn):
    _instrument(conn)
    _section(conn, "t-on:s1")
    got = conn.execute("SELECT in_force_from FROM section").fetchone()[0]
    assert got == date(2020, 1, 1)


@pytest.mark.parametrize("kind,hired_in", [("hire", None), ("transfer", "CA-ON")])
def test_hired_in_is_set_exactly_on_hire_rows(conn, kind, hired_in):
    _person_at(conn)
    with pytest.raises(_errors().CheckViolation):
        with conn.transaction():
            _event(conn, "e1", "2020-01-01", None, kind=kind, hired_in=hired_in)


def test_question_topic_may_be_null(conn):
    conn.execute(
        "INSERT INTO question (id, text, lang, tier, jurisdiction, topic, expected,"
        " expected_reason) VALUES ('q9', 'Q?', 'en', 1, 'CA-ON', NULL, 'refusal', 'NO_SUPPORT')")


def test_parent_must_be_in_the_same_instrument(conn):
    _instrument(conn)
    _instrument(conn, iid="t-two")
    _section(conn, "t-two:s1", iid="t-two")
    _refused(conn, _errors().CheckViolation,
             "INSERT INTO section (id, instrument_id, jurisdiction, parent_id, level, number,"
             " citation, in_force_from) VALUES ('t-on:s1(1)', 't-on', 'CA-ON', 't-two:s1',"
             " 'subsection', '1', 'T, s. 1(1)', '2020-01-01')")


def test_clause_cannot_hang_under_a_clause(conn):
    _instrument(conn)
    _section(conn, "t-on:s1")
    _section(conn, "t-on:s1(a)", parent="t-on:s1", level="clause")
    _refused(conn, _errors().RaiseException,
             "INSERT INTO section (id, instrument_id, jurisdiction, parent_id, level, number,"
             " citation, in_force_from) VALUES ('t-on:s1(a)(b)', 't-on', 'CA-ON', 't-on:s1(a)',"
             " 'clause', 'b', 'T, s. 1(a)(b)', '2020-01-01')")


def test_subsection_parent_must_be_a_section(conn):
    _instrument(conn)
    _section(conn, "t-on:s1")
    _section(conn, "t-on:s1(1)", parent="t-on:s1", level="subsection")
    _refused(conn, _errors().RaiseException,
             "INSERT INTO section (id, instrument_id, jurisdiction, parent_id, level, number,"
             " citation, in_force_from) VALUES ('t-on:s1(1)(2)', 't-on', 'CA-ON', 't-on:s1(1)',"
             " 'subsection', '2', 'T, s. 1(1)(2)', '2020-01-01')")


def test_employment_events_cannot_be_truncated(conn):
    _person_at(conn)
    _event(conn, "e1", "2020-01-01", None)
    _refused(conn, _errors().RaiseException, "TRUNCATE employment_event")


def test_scope_fields_cannot_be_empty(conn):
    _refused(conn, _errors().CheckViolation,
             "INSERT INTO instrument (id, jurisdiction, title, short_cite, kind,"
             " consolidation_date, source_url, licence, ingest_status, read_date, read_method,"
             " scope_rule, scope_citation, scope_url) VALUES ('t-x', 'CA-ON', 'T', 'T',"
             " 'statute', '2026-01-01', 'https://example.org', 'none', 'ingested',"
             " '2026-11-12', 'fixture', 'work_location', '', '')")


def test_jurisdiction_level_matches_its_code(conn):
    _refused(conn, _errors().CheckViolation,
             "INSERT INTO jurisdiction VALUES ('CA-ZZ', 'Not a jurisdiction', 'federal')")


def test_employer_presence_intervals_cannot_overlap(conn):
    _person_at(conn)
    conn.execute("INSERT INTO employer_presence VALUES ('m1', 'CA-ON', 'office', '2020-01-01', NULL)")
    _refused(conn, _errors().RaiseException,
             "INSERT INTO employer_presence VALUES ('m1', 'CA-ON', 'office', '2021-01-01', NULL)")


def test_unresolved_question_needs_person_and_employer(conn):
    with pytest.raises(_errors().CheckViolation):
        with conn.transaction():
            _question(conn, "refusal", "JURISDICTION_UNRESOLVED", jur=None)


@pytest.mark.parametrize("column", ["title", "number"])
def test_title_and_number_cannot_be_empty(conn, column):
    _instrument(conn)
    if column == "title":
        sql = "UPDATE instrument SET title = ''"
    else:
        _section(conn, "t-on:s1")
        sql = "UPDATE section SET number = ''"
    _refused(conn, _errors().CheckViolation, sql)


def test_clause_id_must_extend_its_parent_id(conn):
    _instrument(conn)
    _section(conn, "t-on:s22", number="22")
    with pytest.raises(_errors().CheckViolation):
        with conn.transaction():
            _section(conn, "t-on:s22(1)(a)", parent="t-on:s22", level="clause")


def test_number_must_match_the_id(conn):
    _instrument(conn)
    _section(conn, "t-on:s22")
    with pytest.raises(_errors().CheckViolation):
        with conn.transaction():
            _section(conn, "t-on:s22(2)", parent="t-on:s22", level="subsection", number="9")


def test_section_row_has_a_section_path(conn):
    _instrument(conn)
    with pytest.raises(_errors().CheckViolation):
        with conn.transaction():
            _section(conn, "t-on:s99(1)", number="99")


def test_section_cannot_mix_direct_clauses_and_subsections(conn):
    _instrument(conn)
    _section(conn, "t-on:s22", number="22")
    _section(conn, "t-on:s22(1)", parent="t-on:s22", level="subsection")
    with pytest.raises(_errors().RaiseException):
        with conn.transaction():
            _section(conn, "t-on:s22(a)", parent="t-on:s22", level="clause")


def test_section_with_a_direct_clause_takes_no_subsection(conn):
    _instrument(conn)
    _section(conn, "t-on:s23", number="23")
    _section(conn, "t-on:s23(a)", parent="t-on:s23", level="clause")
    with pytest.raises(_errors().RaiseException):
        with conn.transaction():
            _section(conn, "t-on:s23(1)", parent="t-on:s23", level="subsection")


def test_reference_rows_match_the_reference_module(conn):
    from jurisengine.reference import JURISDICTIONS, REASON_CODES, SCOPE_RULES

    jur = conn.execute("SELECT code, name, level FROM jurisdiction ORDER BY code").fetchall()
    assert jur == sorted((j["code"], j["name"], j["level"]) for j in JURISDICTIONS)
    codes = {r[0] for r in conn.execute("SELECT code FROM reason_code")}
    assert codes == set(REASON_CODES)
    rules = dict(conn.execute("SELECT code, description FROM scope_rule").fetchall())
    assert rules == SCOPE_RULES


def test_every_table_has_row_level_security(conn):
    """D11: no table is readable through the hosted database's Data API roles."""
    rows = conn.execute(
        "SELECT c.relname FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace"
        " WHERE n.nspname = current_schema() AND c.relkind IN ('r', 'p') AND NOT c.relrowsecurity").fetchall()
    assert sorted(r[0] for r in rows) == []


def test_a_role_that_does_not_own_the_tables_reads_no_rows(conn):
    """RLS with no policy denies a granted non-owner (the Data API roles); the owner still reads."""
    schema = conn.execute("SELECT current_schema()").fetchone()[0]
    conn.execute("CREATE ROLE jrag_api_probe NOLOGIN")
    conn.execute(f"GRANT USAGE ON SCHEMA {schema} TO jrag_api_probe")
    conn.execute("GRANT SELECT ON jurisdiction TO jrag_api_probe")
    owner_count = conn.execute("SELECT count(*) FROM jurisdiction").fetchone()[0]
    conn.execute("SET ROLE jrag_api_probe")
    probe_count = conn.execute("SELECT count(*) FROM jurisdiction").fetchone()[0]
    conn.execute("RESET ROLE")
    assert (owner_count, probe_count) == (14, 0)  # the 14 jurisdiction rows (DESIGN 3.1)


def test_hosted_api_roles_lose_their_default_grants(conn):
    """D11: where Supabase's API roles exist and default privileges grant them every table
    privilege (TRUNCATE included, which RLS does not cover), applying the schema revokes them."""
    from pathlib import Path

    schema = Path(__file__).resolve().parents[1] / "db" / "schema.sql"
    for role in ("anon", "authenticated"):
        if not conn.execute("SELECT 1 FROM pg_roles WHERE rolname = %s", (role,)).fetchone():
            conn.execute(f"CREATE ROLE {role} NOLOGIN")
    conn.execute("CREATE SCHEMA api_probe")
    conn.execute("SET search_path TO api_probe, public")
    conn.execute("ALTER DEFAULT PRIVILEGES IN SCHEMA api_probe GRANT ALL ON TABLES TO anon, authenticated")
    conn.execute(schema.read_text(encoding="utf-8"))
    leaks = conn.execute(
        "SELECT c.relname, r.rolname FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace"
        " CROSS JOIN (VALUES ('anon'), ('authenticated')) AS r(rolname)"
        " WHERE n.nspname = 'api_probe' AND c.relkind IN ('r', 'p')"
        " AND (has_table_privilege(r.rolname, c.oid, 'SELECT')"
        "      OR has_table_privilege(r.rolname, c.oid, 'TRUNCATE'))").fetchall()
    assert leaks == []


def test_row_level_security_is_enabled_not_forced(conn):
    """D11: the owner (service, loader, tests) must stay unrestricted."""
    rows = conn.execute(
        "SELECT c.relname FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace"
        " WHERE n.nspname = current_schema() AND c.relkind IN ('r', 'p') AND c.relforcerowsecurity").fetchall()
    assert rows == []


def test_every_view_runs_as_its_caller(conn):
    """A view runs as its owner and bypasses RLS unless security_invoker is set (DESIGN 3.3)."""
    rows = conn.execute(
        "SELECT c.relname FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace"
        " WHERE n.nspname = current_schema() AND c.relkind IN ('v', 'm')"
        " AND NOT coalesce((SELECT o.option_value::boolean FROM pg_options_to_table(c.reloptions) o"
        "                   WHERE o.option_name = 'security_invoker'), false)").fetchall()
    assert rows == []


def test_the_view_check_catches_a_view_without_security_invoker(conn):
    conn.execute("CREATE VIEW open_jurisdictions AS SELECT code FROM jurisdiction")
    with pytest.raises(AssertionError):
        test_every_view_runs_as_its_caller(conn)
    conn.execute("ALTER VIEW open_jurisdictions SET (security_invoker = true)")
    test_every_view_runs_as_its_caller(conn)


@pytest.mark.parametrize("spelling", ["on", "1", "yes", "t", "'True'"])
def test_the_view_check_accepts_true_spellings_other_than_true(conn, spelling):
    conn.execute(f"CREATE VIEW invoker_view WITH (security_invoker = {spelling}) AS SELECT code FROM jurisdiction")
    test_every_view_runs_as_its_caller(conn)


@pytest.mark.parametrize("spelling", ["off", "0", "false", "no"])
def test_the_view_check_flags_false_spellings(conn, spelling):
    """A guard on the boolean cast: the old literal match also flagged these."""
    conn.execute(f"CREATE VIEW invoker_view WITH (security_invoker = {spelling}) AS SELECT code FROM jurisdiction")
    with pytest.raises(AssertionError):
        test_every_view_runs_as_its_caller(conn)
