"""DESIGN 5.12 step 2 tests 1 and 2: the deployed role's table list is the list of tables the
request path's queries name, and the request path sends one statement at a time."""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
APP_ROLE_SQL = ROOT / "db" / "app_role.sql"
SRC = ROOT / "src" / "jurisengine"
QUERY_MODULES = [SRC / "service" / "pg_ports.py", SRC / "service" / "trace_store.py"]
REQUEST_PATH = QUERY_MODULES + sorted((SRC / "web").glob("*.py"))

# A table name after FROM, JOIN or INSERT INTO. A name directly followed by "(" is a function
# call (`websearch_to_tsquery(`); a column list follows a space (`answer_trace (`).
_TABLE = re.compile(r"\b(FROM|JOIN|INSERT INTO)\s+([a-z_][a-z0-9_]*)\b(?!\()")


def queried_tables() -> dict[str, set[str]]:
    """{table: {keywords it follows}} over the SQL text of the Postgres adapter and trace store."""
    found: dict[str, set[str]] = {}
    for path in QUERY_MODULES:
        for keyword, table in _TABLE.findall(path.read_text(encoding="utf-8")):
            found.setdefault(table, set()).add(keyword)
    return found


def sql_array(name: str) -> set[str]:
    """The literal text[] array `name` declares in db/app_role.sql."""
    match = re.search(rf"\b{name}\s+text\[\]\s*:=\s*ARRAY\[([^\]]*)\]", APP_ROLE_SQL.read_text(encoding="utf-8"))
    assert match, f"db/app_role.sql declares no {name} array"
    return set(re.findall(r"'([a-z_][a-z0-9_]*)'", match.group(1)))


def test_the_queries_name_the_tables_this_test_expects():
    """Guards the parser itself: a regex that found nothing would make the next test vacuous."""
    tables = queried_tables()
    assert {"section", "section_text", "instrument", "answer_trace"} <= set(tables)
    assert "websearch_to_tsquery" not in tables and "in_force_on" not in tables
    assert tables["answer_trace"] == {"FROM", "INSERT INTO"}


def test_the_role_reads_exactly_the_tables_the_queries_name():
    assert sql_array("read_tables") == set(queried_tables())


def test_the_role_inserts_only_into_answer_trace():
    inserted = {t for t, keywords in queried_tables().items() if "INSERT INTO" in keywords}
    assert sql_array("append_tables") == inserted == {"answer_trace"}


def test_no_batch_execution_in_the_request_path():
    """The pooler's transaction mode supports no pipelining; psycopg 3.3.6's executemany uses a
    pipeline when libpq supports one (psycopg/cursor.py, read 13 Nov 2026)."""
    for path in REQUEST_PATH:
        text = path.read_text(encoding="utf-8")
        for banned in ("executemany", ".pipeline(", ".copy("):
            assert banned not in text, f"{path.name} uses {banned}"


def do_blocks() -> list[str]:
    """The bodies of the script's DO blocks, in order."""
    return re.findall(r"DO \$\$(.*?)\$\$;", APP_ROLE_SQL.read_text(encoding="utf-8"), re.S)


def test_the_first_block_stops_on_any_membership_of_the_role():
    """Read without a database; the db test in tests/web/test_role_db.py runs the stop."""
    first = do_blocks()[0]
    assert "pg_auth_members" in first and "RAISE EXCEPTION" in first


def test_the_last_block_checks_every_granted_privilege_is_held():
    """Read without a database: a GRANT by a runner without grant option only warns, so the
    script's last block reads back the schema USAGE, the table privileges and the EXECUTE."""
    last = do_blocks()[-1]
    for check in ("has_table_privilege(", "RAISE EXCEPTION"):
        assert check in last, check


def test_the_usage_and_execute_checks_read_the_role_s_own_acl_entry():
    """PUBLIC holds USAGE on the public schema (PostgreSQL 15 and later) and EXECUTE on every
    function by default, so has_schema_privilege and has_function_privilege pass for jrag_app
    even when its own GRANT did nothing. The last block reads the ACL entries for jrag_app
    instead (a NULL ACL gives aclexplode no rows, so defaults count as not granted)."""
    last = do_blocks()[-1]
    assert "has_schema_privilege(" not in last and "has_function_privilege(" not in last
    for check in ("aclexplode(n.nspacl)", "aclexplode(p.proacl)", "'jrag_app'::regrole",
                  "privilege_type = 'USAGE'", "privilege_type = 'EXECUTE'"):
        assert check in last, check
