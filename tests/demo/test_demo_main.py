"""The demo command's two untested paths (coverage report, docs/COVERAGE.md): the Postgres
wiring (connect from JRAG_DATABASE_URL, run the flow, commit the stored traces) and the
database-error branch, which prints only the error's class, never its text (D11)."""
import psycopg
import pytest

from jurisengine.demo import __main__ as demo_main
from jurisengine.service.trace_store import PgTraceStore

SEED = ["--seed", "data/seed"]


class FakeConn:
    def __init__(self):
        self.events = []

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.events.append("closed")
        return False

    def commit(self):
        self.events.append("commit")


@pytest.fixture
def fake_postgres(monkeypatch):
    conn = FakeConn()
    monkeypatch.setattr("jurisengine.dbconnect.connect", lambda: conn)
    monkeypatch.setattr("jurisengine.service.pg_ports.PgPorts", lambda c, lang: ("ports", c, lang))
    return conn


def test_postgres_runs_the_flow_on_the_database_and_commits_the_traces(monkeypatch, fake_postgres):
    seen = {}

    def flow(ports, store, events, columns):
        seen["ports"], seen["store"], seen["files"] = ports, store, (events, columns)
        fake_postgres.events.append("flow")
        return 0

    monkeypatch.setattr(demo_main, "run_flow", flow)
    assert demo_main.main(["--adapter", "postgres", *SEED]) == 0
    assert seen["ports"] == ("ports", fake_postgres, "en")
    assert seen["files"] == (demo_main.DEFAULT_EVENTS, None)
    assert isinstance(seen["store"], PgTraceStore)  # traces go to answer_trace, not memory
    assert fake_postgres.events == ["flow", "commit", "closed"]


def test_postgres_returns_the_flow_exit_code(monkeypatch, fake_postgres):
    monkeypatch.setattr(demo_main, "run_flow", lambda *a: 1)
    assert demo_main.main(["--adapter", "postgres", *SEED]) == 1


def test_a_database_error_prints_its_class_only_and_exits_2(monkeypatch, fake_postgres, capsys):
    secret = "connection to server at db.example failed: password=hunter2"

    def flow(*args):
        raise psycopg.OperationalError(secret)

    monkeypatch.setattr(demo_main, "run_flow", flow)
    assert demo_main.main(["--adapter", "postgres", *SEED]) == 2
    err = capsys.readouterr().err
    assert err.strip() == "error: database error (OperationalError)"
    assert "hunter2" not in err and "db.example" not in err


def test_the_event_and_column_files_given_reach_the_flow(monkeypatch, fake_postgres, tmp_path):
    seen = {}
    monkeypatch.setattr(demo_main, "run_flow", lambda p, s, e, c: seen.update(files=(e, c)) or 0)
    events, columns = tmp_path / "events.csv", tmp_path / "columns.json"
    demo_main.main(["--adapter", "postgres", *SEED, "--events", str(events), "--columns", str(columns)])
    assert seen["files"] == (events, columns)


def test_a_failed_connection_prints_its_class_only_and_exits_2(monkeypatch, capsys):
    def refuse():
        raise psycopg.OperationalError("connection to server at db.example failed: password=hunter2")

    monkeypatch.setattr("jurisengine.dbconnect.connect", refuse)
    assert demo_main.main(["--adapter", "postgres", *SEED]) == 2
    err = capsys.readouterr().err
    assert err.strip() == "error: database error (OperationalError)"
    assert "hunter2" not in err


def test_an_unexpected_non_database_error_is_not_swallowed(monkeypatch, fake_postgres):
    def flow(*args):
        raise RuntimeError("a bug")

    monkeypatch.setattr(demo_main, "run_flow", flow)
    with pytest.raises(RuntimeError, match="a bug"):
        demo_main.main(["--adapter", "postgres", *SEED])
