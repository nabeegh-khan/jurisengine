"""checks CLI modes and database errors that need no database (DESIGN 4, D11, #25)."""
import pytest

from jurisengine.checks import __main__ as checks_cli
from jurisengine.checks.db import DatabaseSnapshotError, read_db_snapshot

SECRET = "S3CRET-sentinel-pw"


@pytest.mark.parametrize("extra", [["--fixtures", "x"], ["--seed", "x"], ["--questions", "x"]])
def test_database_mode_excludes_files(extra, tmp_path, monkeypatch):
    monkeypatch.setenv("JRAG_DATABASE_URL", "postgresql://from-the-environment")
    with pytest.raises(SystemExit):
        checks_cli.main(["--database", "--locales", str(tmp_path)] + extra)


def test_database_mode_needs_the_environment_variable(tmp_path, monkeypatch, capsys):
    monkeypatch.delenv("JRAG_DATABASE_URL", raising=False)
    with pytest.raises(SystemExit):
        checks_cli.main(["--database", "--locales", str(tmp_path)])
    assert "JRAG_DATABASE_URL" in capsys.readouterr().err


def test_no_url_argument_exists(tmp_path):
    with pytest.raises(SystemExit):
        checks_cli.main(["--database-url", "postgresql://x", "--locales", str(tmp_path)])


def test_file_mode_needs_fixtures_and_seed(tmp_path):
    with pytest.raises(SystemExit):
        checks_cli.main(["--locales", str(tmp_path), "--fixtures", str(tmp_path)])


def test_a_bad_url_never_prints_the_password(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("JRAG_DATABASE_URL", f"postgresql//admin:{SECRET}@db.example/x")
    assert checks_cli.main(["--database", "--locales", str(tmp_path)]) == 2
    captured = capsys.readouterr()
    assert SECRET not in captured.err + captured.out
    assert "JRAG_DATABASE_URL" in captured.err


class _EmptyCursor:
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def execute(self, *args):
        pass

    def fetchall(self):
        return []


class _EmptyDatabase:
    def cursor(self, **kw):
        return _EmptyCursor()

    def close(self):
        pass


def test_a_database_with_no_reference_rows_is_an_error():
    # RLS or a wrong search_path can hide every row; the checks must not pass on nothing.
    with pytest.raises(DatabaseSnapshotError, match="reason_code"):
        read_db_snapshot(_EmptyDatabase())


def test_cli_reports_a_hidden_database_as_an_input_error(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("JRAG_DATABASE_URL", "postgresql://from-the-environment")
    monkeypatch.setattr(checks_cli, "open_database", lambda: _EmptyDatabase())
    assert checks_cli.main(["--database", "--locales", str(tmp_path)]) == 2
    assert "error:" in capsys.readouterr().err


def test_database_mode_connects_through_dbconnect(monkeypatch):
    from jurisengine import dbconnect
    sentinel = object()
    monkeypatch.setattr(dbconnect, "connect", lambda: sentinel)
    assert checks_cli.open_database() is sentinel


def test_a_connection_failure_is_an_input_error_without_the_url(tmp_path, monkeypatch, capsys):
    from jurisengine import dbconnect
    url = f"postgresql://admin:{SECRET}@db.example/x"
    monkeypatch.setenv("JRAG_DATABASE_URL", url)

    def refuse():
        raise dbconnect.DatabaseConnectError("could not connect (OperationalError; details withheld)")

    monkeypatch.setattr(dbconnect, "connect", refuse)
    assert checks_cli.main(["--database", "--locales", str(tmp_path)]) == 2
    captured = capsys.readouterr()
    assert captured.err.startswith("error: could not connect")
    assert SECRET not in captured.err + captured.out and url not in captured.err
