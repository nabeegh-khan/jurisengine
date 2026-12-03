"""A connection string can hold a password (D11): no error path may print it, and a
database the service cannot reach is an input error (exit 2), not a traceback."""
import pytest

from jurisengine.load.__main__ import main as load_main
from jurisengine.service.cli import main as cli_main
from test_cli import setup
from test_load_cli import fresh_schema_url  # noqa: F401  (pytest fixture)

MARKER = "MARKERPW7731"
MALFORMED = f"postgresql//jrag:{MARKER}@db.example.invalid/db"  # missing ':' after the scheme
UNREACHABLE = f"postgresql://jrag:{MARKER}@127.0.0.1:1/db?connect_timeout=2"


@pytest.mark.parametrize("url", [MALFORMED, UNREACHABLE])
def test_loader_connect_failure_never_prints_the_connection_string(tmp_path, monkeypatch, capsys, url):
    fixtures, seed = setup(tmp_path)
    monkeypatch.setenv("JRAG_DATABASE_URL", url)
    code = load_main(["--fixtures", str(fixtures), "--seed", str(seed)])
    out = capsys.readouterr()
    assert code == 2
    assert MARKER not in out.out + out.err
    assert out.err.startswith("error: could not connect to the database named by JRAG_DATABASE_URL")


@pytest.mark.parametrize("url", [MALFORMED, UNREACHABLE])
def test_cli_ask_connect_failure_never_prints_the_connection_string(tmp_path, monkeypatch, capsys, url):
    _, seed = setup(tmp_path)
    monkeypatch.setenv("JRAG_DATABASE_URL", url)
    code = cli_main(["ask", "--adapter", "postgres", "--seed", str(seed), "--jurisdiction", "CA-ON",
                     "overtime hours"])
    out = capsys.readouterr()
    assert code == 2
    assert MARKER not in out.out + out.err
    assert out.err.startswith("error: could not connect to the database named by JRAG_DATABASE_URL")


@pytest.mark.db
def test_a_database_error_mid_run_prints_only_its_class(tmp_path, monkeypatch, capsys, fresh_schema_url):
    """An empty schema: connecting works, the first query fails (UndefinedTable)."""
    import os

    _, seed = setup(tmp_path)
    monkeypatch.setenv("JRAG_DATABASE_URL", os.environ["JRAG_DATABASE_URL"] + f"&application_name={MARKER}")
    code = cli_main(["ask", "--adapter", "postgres", "--seed", str(seed), "--jurisdiction", "CA-ON",
                     "overtime hours"])
    out = capsys.readouterr()
    assert code == 2
    assert out.err.strip() == "error: database error (UndefinedTable)"


def test_loader_shows_data_errors_but_only_the_class_of_connection_errors():
    import psycopg

    from jurisengine.load.__main__ import _describe

    lost = psycopg.OperationalError(f"connection to server at db.example.invalid, user jrag {MARKER}")
    assert _describe(lost) == "database connection error (OperationalError)"
    bad_row = psycopg.errors.ForeignKeyViolation("key (location_id)=(l9) is not present")
    assert _describe(bad_row) == "ForeignKeyViolation: key (location_id)=(l9) is not present"



def test_psycopg_warnings_never_reach_the_terminal():
    """psycopg logs a failed rollback with the connection summary (host, port, user). With no
    handler, Python's fallback handler prints it to stderr (D11). Run in a fresh interpreter:
    pytest's own logging handler would hide the fallback."""
    import subprocess
    import sys

    code = ("import logging, jurisengine.dbconnect; logging.getLogger('psycopg')"
            f".warning('error ignored in rollback on <connection host={MARKER}>')")
    result = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True)
    assert MARKER not in result.stderr + result.stdout
