"""DESIGN 5.12 step 2 tests 9 and 10 (db, run in CI): `db/app_role.sql` gives `jrag_app` exactly
what the page needs, and DESIGN 5.10 test 1 passes over HTTP on Postgres under that role.

The role is cluster-wide; its grants and policies live in a throwaway schema dropped afterwards.
The test sets a random password on the local test server only (conftest refuses a non-local
URL, D11) and clears it again at the end."""
import secrets
import uuid
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from test_app_role import APP_ROLE_SQL, sql_array

pytestmark = pytest.mark.db

ROOT = Path(__file__).resolve().parents[2]
SCHEMA_SQL = ROOT / "db" / "schema.sql"
QUESTION = "How much overtime is this employee owed this week?"
ROLE = "jrag_app"


def owner(database_url, schema):
    import psycopg

    conn = psycopg.connect(database_url, autocommit=True)
    conn.execute(f"SET search_path TO {schema}, public")
    return conn


@pytest.fixture(scope="module")
def role_db(database_url):
    """(schema, role URL): schema applied, corpus and seed loaded, app_role.sql run once."""
    from psycopg import sql
    from psycopg.conninfo import make_conninfo

    from jurisengine.load import load_all

    schema, password = f"role_{uuid.uuid4().hex[:8]}", secrets.token_urlsafe(24)
    with owner(database_url, "public") as conn:
        conn.execute(f"CREATE SCHEMA {schema}")
    with owner(database_url, schema) as conn:
        conn.execute(SCHEMA_SQL.read_text(encoding="utf-8"))
        load_all(conn, sorted((ROOT / "data" / "corpus").glob("*.txt")), ROOT / "data" / "seed")
        conn.execute(APP_ROLE_SQL.read_text(encoding="utf-8"))
        conn.execute(sql.SQL("ALTER ROLE {} PASSWORD {}").format(sql.Identifier(ROLE), sql.Literal(password)))
    url = make_conninfo(database_url, user=ROLE, password=password, options=f"-csearch_path={schema},public")
    yield schema, url
    with owner(database_url, "public") as conn:
        conn.execute(f"DROP SCHEMA {schema} CASCADE")
        conn.execute(f"ALTER ROLE {ROLE} PASSWORD NULL")


@pytest.fixture
def as_role(role_db):
    import psycopg

    with psycopg.connect(role_db[1], autocommit=True, prepare_threshold=None) as conn:
        yield conn


def grants(database_url, schema):
    """Everything the script decides, as sets: table grants, function grants, policies."""
    with owner(database_url, schema) as conn:
        tables = conn.execute("SELECT table_name, privilege_type FROM information_schema.role_table_grants"
                              " WHERE grantee = %s AND table_schema = %s", (ROLE, schema)).fetchall()
        routines = conn.execute("SELECT routine_name, privilege_type FROM information_schema.role_routine_grants"
                                " WHERE grantee = %s AND routine_schema = %s", (ROLE, schema)).fetchall()
        policies = conn.execute("SELECT tablename, policyname, cmd, roles::text, permissive, qual, with_check"
                                " FROM pg_policies WHERE schemaname = %s", (schema,)).fetchall()
    return set(tables), set(routines), set(policies)


def expected_policies(reads, appends):
    """The script's policies as pg_policies shows them: each one for jrag_app alone (a policy
    `TO PUBLIC` would show `{public}`), permissive, USING (true) on reads, WITH CHECK (true) on
    the append."""
    read = {(t, "jrag_app_read", "SELECT", "{jrag_app}", "PERMISSIVE", "true", None) for t in reads}
    append = {(t, "jrag_app_append", "INSERT", "{jrag_app}", "PERMISSIVE", None, "true") for t in appends}
    return read | append


def run_script(database_url, schema):
    with owner(database_url, schema) as conn:
        conn.execute(APP_ROLE_SQL.read_text(encoding="utf-8"))


def test_the_role_logs_in_with_no_power_attributes(as_role):
    row = as_role.execute("SELECT rolcanlogin, rolsuper, rolcreatedb, rolcreaterole, rolreplication,"
                          " rolbypassrls FROM pg_roles WHERE rolname = current_user").fetchone()
    assert row == (True, False, False, False, False, False)


def test_the_grants_are_exactly_the_script_lists(database_url, role_db):
    tables, routines, policies = grants(database_url, role_db[0])
    reads, appends = sql_array("read_tables"), sql_array("append_tables")
    assert tables == {(t, "SELECT") for t in reads} | {(t, "INSERT") for t in appends}
    assert routines == {("in_force_on", "EXECUTE")}
    assert policies == expected_policies(reads, appends)


def test_a_second_run_gives_the_same_grants(database_url, role_db):
    before = grants(database_url, role_db[0])
    run_script(database_url, role_db[0])
    assert grants(database_url, role_db[0]) == before


def test_each_allowed_statement_works(as_role):
    for table in sorted(sql_array("read_tables")):
        as_role.execute(f"SELECT count(*) FROM {table}").fetchone()
    assert as_role.execute("SELECT count(*) FROM section").fetchone()[0] > 0  # the policy lets rows through
    assert as_role.execute("SELECT in_force_on('2020-01-01', NULL, '2026-11-12')").fetchone()[0] is True
    trace_id = str(uuid.uuid4())
    as_role.execute("INSERT INTO answer_trace (trace_id, request, outcome) VALUES (%s, '{}', '{}')", (trace_id,))
    assert as_role.execute("SELECT count(*) FROM answer_trace WHERE trace_id = %s", (trace_id,)).fetchone()[0] == 1


@pytest.mark.parametrize("statement", [
    "UPDATE section SET heading = 'x'",
    "DELETE FROM section",
    "TRUNCATE section",
    "UPDATE answer_trace SET outcome = '{}'",
    "DELETE FROM answer_trace",
    "TRUNCATE answer_trace",
    "INSERT INTO person (id) VALUES ('p-intruder')",
    "INSERT INTO section_text (section_id, lang, text) VALUES ('x', 'en', 'x')",
    "SELECT count(*) FROM question",
    "CREATE TABLE intruder (i int)",
    "ALTER TABLE section ADD COLUMN intruder int",
    "DROP TABLE section",
])
def test_each_forbidden_statement_is_refused(as_role, statement):
    import psycopg

    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        as_role.execute(statement)


@pytest.mark.parametrize("statement", [
    "CREATE TABLE {schema}.intruder (i int)",
    "CREATE VIEW {schema}.intruder AS SELECT 1 AS i",
    "CREATE FUNCTION {schema}.intruder() RETURNS int LANGUAGE sql AS 'SELECT 1'",
    "CREATE SCHEMA intruder",
])
def test_no_object_can_be_created_in_the_schema_or_the_database(as_role, role_db, statement):
    import psycopg

    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        as_role.execute(statement.format(schema=role_db[0]))


def test_a_direct_create_grant_on_the_schema_is_revoked(database_url, role_db):
    with owner(database_url, role_db[0]) as conn:
        conn.execute(f"GRANT CREATE ON SCHEMA {role_db[0]} TO {ROLE}")
    run_script(database_url, role_db[0])
    with owner(database_url, role_db[0]) as conn:
        held = conn.execute("SELECT has_schema_privilege(%s, %s, 'CREATE')", (ROLE, role_db[0])).fetchone()[0]
    assert held is False


def test_the_script_stops_if_create_on_any_schema_reaches_the_role_through_public(database_url, role_db):
    """A privilege held through PUBLIC cannot be revoked from one role, so the script refuses to
    finish instead, here for a schema other than the one it grants in."""
    import psycopg

    other = f"{role_db[0]}_open"
    with owner(database_url, "public") as conn:
        conn.execute(f"CREATE SCHEMA {other}")
        conn.execute(f"GRANT CREATE ON SCHEMA {other} TO PUBLIC")
    try:
        with pytest.raises(psycopg.errors.RaiseException, match=other):
            run_script(database_url, role_db[0])
    finally:
        with owner(database_url, "public") as conn:
            conn.execute(f"DROP SCHEMA {other}")


def test_temporary_tables_stay_in_the_sessions_own_schema(as_role, role_db):
    """The one creation left: PostgreSQL's default gives PUBLIC TEMPORARY on the database, which
    the script does not revoke (it would change every role on a shared database). A temporary
    table lands in the session's own pg_temp schema and is dropped when the session ends."""
    as_role.execute("CREATE TEMP TABLE scratch (i int)")
    schema = as_role.execute("SELECT n.nspname FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace"
                             " WHERE c.oid = 'scratch'::regclass").fetchone()[0]
    assert schema.startswith("pg_temp_")
    assert as_role.execute("SELECT to_regclass(%s)", (f"{role_db[0]}.scratch",)).fetchone()[0] is None


@pytest.mark.parametrize("attribute", ["SUPERUSER", "BYPASSRLS", "CREATEDB", "CREATEROLE", "REPLICATION"])
def test_the_script_stops_if_the_existing_role_has_a_power_attribute(database_url, role_db, attribute):
    """CREATE ROLE runs only when the role is absent, so an existing role's attributes would
    otherwise be kept as they are."""
    import psycopg

    with owner(database_url, "public") as conn:
        conn.execute(f"ALTER ROLE {ROLE} {attribute}")
    try:
        with pytest.raises(psycopg.errors.RaiseException, match=attribute.lower()):
            run_script(database_url, role_db[0])
    finally:
        with owner(database_url, "public") as conn:
            conn.execute(f"ALTER ROLE {ROLE} NO{attribute}")


def database_create(verb, database_url):
    """GRANT or REVOKE CREATE on the test database to or from the role."""
    from psycopg import sql

    with owner(database_url, "public") as conn:
        database = conn.execute("SELECT current_database()").fetchone()[0]
        direction = "TO" if verb == "GRANT" else "FROM"
        conn.execute(sql.SQL(verb + " CREATE ON DATABASE {} " + direction + " {}").format(
            sql.Identifier(database), sql.Identifier(ROLE)))


def test_the_script_stops_if_the_role_can_create_schemas_in_the_database(database_url, role_db):
    import psycopg

    try:
        database_create("GRANT", database_url)
        with pytest.raises(psycopg.errors.RaiseException, match="create schemas"):
            run_script(database_url, role_db[0])
    finally:
        database_create("REVOKE", database_url)


@pytest.mark.parametrize("granted", ["pg_read_all_data", "throwaway"])
def test_the_script_stops_if_the_existing_role_belongs_to_any_role(database_url, role_db, granted):
    """A membership passes on the other role's privileges, which the script's grants would not
    show; a predefined role and a throwaway one each stop it."""
    import psycopg

    member_of = f"jrag_probe_{uuid.uuid4().hex[:8]}" if granted == "throwaway" else granted
    try:
        with owner(database_url, "public") as conn:
            if granted == "throwaway":
                conn.execute(f"CREATE ROLE {member_of} NOLOGIN")
            conn.execute(f"GRANT {member_of} TO {ROLE}")
        with pytest.raises(psycopg.errors.RaiseException, match=member_of):
            run_script(database_url, role_db[0])
    finally:
        with owner(database_url, "public") as conn:
            if granted == "throwaway":
                conn.execute(f"DROP ROLE IF EXISTS {member_of}")  # its memberships go with it
            else:
                conn.execute(f"REVOKE {member_of} FROM {ROLE}")


def granted_table_privileges():
    return {(t, "SELECT") for t in sql_array("read_tables")} | {(t, "INSERT") for t in sql_array("append_tables")}


def own_acl_entries(conn, schema):
    """(USAGE, EXECUTE) as the script's self-check reads them: from jrag_app's own ACL entry on
    the schema and on in_force_on, not through PUBLIC."""
    return conn.execute(
        "SELECT EXISTS (SELECT 1 FROM pg_namespace n, aclexplode(n.nspacl) a WHERE n.nspname = %s"
        "               AND a.grantee = %s::regrole::oid AND a.privilege_type = 'USAGE'),"
        "       EXISTS (SELECT 1 FROM pg_proc p, aclexplode(p.proacl) a WHERE p.oid = %s::regprocedure"
        "               AND a.grantee = %s::regrole::oid AND a.privilege_type = 'EXECUTE')",
        (schema, ROLE, f"{schema}.in_force_on(date, date, date)", ROLE)).fetchone()


def test_a_normal_run_passes_the_final_self_check_without_a_warning(database_url, role_db):
    """The script's last check raises if a privilege it granted is not held (a GRANT by a runner
    without grant option only warns). The table owner always holds grant option, so that failure
    cannot be produced here; this shows a normal run passes the check, warns about nothing, and
    leaves every privilege the check reads held."""
    schema, warnings = role_db[0], []

    def on_notice(diag):
        if diag.severity_nonlocalized == "WARNING":
            warnings.append(diag.message_primary)
    with owner(database_url, schema) as conn:
        conn.add_notice_handler(on_notice)
        conn.execute(APP_ROLE_SQL.read_text(encoding="utf-8"))
        usage, execute = conn.execute(
            "SELECT has_schema_privilege(%s, %s, 'USAGE'), has_function_privilege(%s, %s, 'EXECUTE')",
            (ROLE, schema, ROLE, f"{schema}.in_force_on(date, date, date)")).fetchone()
        held = {(table, privilege) for table, privilege in granted_table_privileges()
                if conn.execute("SELECT has_table_privilege(%s, %s, %s)",
                                (ROLE, f"{schema}.{table}", privilege)).fetchone()[0]}
        own = own_acl_entries(conn, schema)
    assert warnings == []
    assert (usage, execute) == (True, True)
    assert own == (True, True)
    assert held == granted_table_privileges()


def test_public_usage_and_execute_satisfy_has_privilege_but_not_the_self_check(database_url, role_db):
    """Why the self-check reads the ACL: with jrag_app's own USAGE and EXECUTE revoked and PUBLIC
    holding both (PUBLIC has EXECUTE on functions by default; USAGE is granted here), the
    has_*_privilege functions still say the role holds them, while its own ACL entries are gone,
    which is what the script's last block checks."""
    schema = role_db[0]
    fn = f"{schema}.in_force_on(date, date, date)"
    try:
        with owner(database_url, schema) as conn:
            conn.execute(f"GRANT USAGE ON SCHEMA {schema} TO PUBLIC")
            conn.execute(f"REVOKE USAGE ON SCHEMA {schema} FROM {ROLE}")
            conn.execute(f"REVOKE EXECUTE ON FUNCTION {fn} FROM {ROLE}")
            via_public = conn.execute("SELECT has_schema_privilege(%s, %s, 'USAGE'),"
                                      " has_function_privilege(%s, %s, 'EXECUTE')",
                                      (ROLE, schema, ROLE, fn)).fetchone()
            own = own_acl_entries(conn, schema)
        assert via_public == (True, True)
        assert own == (False, False)
    finally:
        with owner(database_url, schema) as conn:
            conn.execute(f"REVOKE USAGE ON SCHEMA {schema} FROM PUBLIC")
        run_script(database_url, schema)


def test_demo_page_test_1_passes_on_postgres_under_the_role(role_db):
    """DESIGN 5.10 test 1 over HTTP, on the deployed app over a jrag_app connection. The CI
    database has no SSL, so this connection omits sslmode=require (asserted with fakes instead)."""
    import psycopg

    from jurisengine.web.deployed import build_app

    app = build_app(connect=lambda: psycopg.connect(role_db[1], autocommit=True, prepare_threshold=None))
    client = TestClient(app)

    def ask(record_id):
        response = client.post("/api/answer", json={"question": QUESTION, "record_id": record_id})
        assert response.status_code == 200, response.text
        return response.json()

    def cited(body):
        return {c["section_id"] for c in body["citations"]}

    def figure(body):
        return body["amount"]["owed"], body["amount"]["rate"]

    on = ask("on-worker")
    assert (on["status"], on["jurisdiction"], figure(on)) == ("answer", "CA-ON", (2, 1.5))
    assert "on-esa-2000:s22(1)" in cited(on)
    bc = ask("bc-worker")
    assert (bc["status"], bc["jurisdiction"], figure(bc), bc["amount"]["capped"]) == ("answer", "CA-BC", (6, 1.5), True)
    assert "bc-esa-1996:s40(2)" in cited(bc)
    sup = ask("on-supervisor")
    assert (sup["status"], sup["reason_code"]) == ("refusal", "NOT_APPLICABLE")
    assert [r["citation"] for r in sup["exemption_refs"]] == ["O. Reg. 285/01, s. 8(b)"]
    qc = ask("quebec-worker")
    assert (qc["status"], qc["jurisdiction"], qc["reason_code"], qc["amount"]) == ("refusal", "CA-QC", "NOT_COVERED", None)
    none = ask("no-place")
    assert (none["status"], none["reason_code"], none["amount"]) == ("refusal", "JURISDICTION_UNRESOLVED", None)
    assert [c["code"] for c in none["clarify"]] == ["work_location"]
    fed = ask("federal-worker")
    assert (fed["status"], fed["jurisdiction"], figure(fed)) == ("answer", "CA", (6, 1.5))
    assert {"ca-clc-1985:s169(1)", "ca-clc-1985:s174(1)"} <= cited(fed)
    ab = ask("alberta-worker")  # DESIGN 5.10 test 1, added 14 Nov 2026
    assert (ab["status"], ab["jurisdiction"], figure(ab), ab["amount"]["rule"]) == ("answer", "CA-AB", (2, 1.5), "greater")
    assert cited(ab) == {"ab-esc-2000:s21(a)", "ab-esc-2000:s21(b)", "ab-esc-2000:s22(1)"} and all(c.startswith("ab-esc-2000:") for c in cited(ab))
    trace = client.get(f"/api/trace/{on['trace_id']}")
    assert trace.status_code == 200 and trace.json()["outcome"]["jurisdiction"] == "CA-ON"
