"""DESIGN 5.12 step 2 tests 5 to 8: the deployed entrypoint. Lazy connect, the deployed
connection options, the reconnect rule and the fixed 503 body. Fakes stand in for the database:
the ports and trace store are the memory adapter's, wrapped so a chosen call fails."""
import logging
import subprocess
import sys
from pathlib import Path

import psycopg
import pytest
from fastapi.testclient import TestClient

from jurisengine.dbconnect import DatabaseConnectError
from jurisengine.service.memory_ports import MemoryPorts
from jurisengine.service.trace_store import MemoryTraceStore

ROOT = Path(__file__).resolve().parents[2]
QUESTION = "How much overtime is this employee owed this week?"
UNAVAILABLE = {"detail": "service unavailable"}
MARKER = "PWMARKER5521"
PLANTED = f"postgresql://jrag_app:{MARKER}@db.example.invalid:6543/postgres"


@pytest.fixture(scope="module")
def memory_ports():
    return MemoryPorts.from_files(sorted((ROOT / "data" / "corpus").glob("*.txt")), ROOT / "data" / "seed", "en")


class FakeConn:
    def __init__(self) -> None:
        self.closed = self.broken = False

    def close(self) -> None:
        self.closed = True


def failure(kind: str, conn: FakeConn) -> psycopg.Error:
    """A dropped connection (the pooler closed it while idle) or an error on a live one."""
    if kind == "drop":
        conn.closed = conn.broken = True
        return psycopg.OperationalError(f"server closed the connection unexpectedly {PLANTED}")
    return psycopg.errors.UndefinedTable(f"relation does not exist {PLANTED}")


class FailingPorts:
    def __init__(self, world, conn, method, kind):
        self._world, self._conn, self._method, self._kind = world, conn, method, kind

    def __getattr__(self, name):
        attr = getattr(self._world.ports, name)
        if name != self._method:
            return attr

        def fail(*args, **kwargs):
            self._world.failed_calls += 1
            raise failure(self._kind, self._conn)
        return fail


class FakeStore:
    def __init__(self, world, conn, method=None, kind=None):
        self._world, self._conn, self._method, self._kind = world, conn, method, kind

    def put(self, request, outcome):
        self._world.put_attempts += 1
        if self._method == "put":
            raise failure(self._kind, self._conn)
        self._world.stored += 1
        return self._world.memory.put(request, outcome)

    def get(self, trace_id):
        return self._world.memory.get(trace_id)


class World:
    """Connections numbered in the order they are opened; `plan` makes one call fail on one."""

    def __init__(self, ports, plan=None, connect_fails=0):
        self.ports, self.plan, self.connect_fails = ports, plan or {}, connect_fails
        self.memory, self.conns, self.put_attempts, self.stored = MemoryTraceStore(), [], 0, 0
        self.failed_calls = 0  # calls that reached a planned failure, retries included

    def connect(self):
        if self.connect_fails:
            self.connect_fails -= 1
            raise DatabaseConnectError("could not connect to the database named by JRAG_DATABASE_URL")
        self.conns.append(FakeConn())
        return self.conns[-1]

    def parts(self, conn):
        where, method, kind = self.plan.get(self.conns.index(conn), (None, None, None))
        ports = FailingPorts(self, conn, method, kind) if where == "ports" else self.ports
        store = FakeStore(self, conn, method, kind) if where == "store" else FakeStore(self, conn)
        return ports, store


def client_for(world):
    from jurisengine.web.deployed import build_app
    return TestClient(build_app(connect=world.connect, parts=world.parts))


def ask(client, record_id="on-worker"):
    return client.post("/api/answer", json={"question": QUESTION, "record_id": record_id})


def test_importing_the_entrypoint_needs_no_database_and_no_variable():
    code = ("import os, psycopg\n"
            "os.environ.pop('JRAG_DATABASE_URL', None)\n"
            "def boom(*a, **k): raise SystemExit('connected at import')\n"
            "psycopg.connect = boom\n"
            "from fastapi import FastAPI\n"
            "import jurisengine.web.deployed as deployed\n"
            "assert isinstance(deployed.app, FastAPI)\n")
    run = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=120)
    assert run.returncode == 0, run.stderr


def test_the_page_and_the_record_list_open_no_connection(memory_ports):
    world = World(memory_ports)
    client = client_for(world)
    assert client.get("/").status_code == 200
    assert client.get("/api/records").status_code == 200
    assert world.conns == []


def test_the_first_answer_connects_and_the_second_reuses_it(memory_ports):
    world = World(memory_ports)
    client = client_for(world)
    assert ask(client).status_code == ask(client).status_code == 200
    assert len(world.conns) == 1 and world.stored == 2


def test_the_entrypoint_opens_with_autocommit_no_prepared_statements_and_ssl(monkeypatch):
    monkeypatch.delenv("PGSSLMODE", raising=False)
    from jurisengine.web import deployed

    calls = []
    monkeypatch.setenv("JRAG_DATABASE_URL", "postgresql://u@db.example/x")
    monkeypatch.setattr(psycopg, "connect", lambda url, **kw: calls.append(kw) or FakeConn())
    deployed.open_connection()
    assert calls == [{"connect_timeout": 10, "autocommit": True, "prepare_threshold": None, "sslmode": "require"}]


def test_the_module_app_uses_the_deployed_options(monkeypatch):
    monkeypatch.delenv("PGSSLMODE", raising=False)
    from jurisengine.web import deployed

    calls = []

    def refuse(url, **kw):
        calls.append(kw)
        raise psycopg.OperationalError("no route to host")
    monkeypatch.setenv("JRAG_DATABASE_URL", "postgresql://u@db.example/x")
    monkeypatch.setattr(psycopg, "connect", refuse)
    response = ask(TestClient(deployed.app))
    assert (response.status_code, response.json()) == (503, UNAVAILABLE)
    assert calls and all(kw["sslmode"] == "require" and kw["autocommit"] for kw in calls)


def test_a_dropped_connection_before_the_insert_reconnects_once_and_reruns(memory_ports):
    world = World(memory_ports, plan={0: ("ports", "facts", "drop")})
    response = ask(client_for(world))
    assert response.status_code == 200 and response.json()["jurisdiction"] == "CA-ON"
    assert len(world.conns) == 2 and world.conns[0].closed
    assert world.stored == 1


def test_a_second_failure_answers_503(memory_ports):
    world = World(memory_ports, plan={0: ("ports", "facts", "drop"), 1: ("ports", "facts", "drop")})
    response = ask(client_for(world))
    assert (response.status_code, response.json()) == (503, UNAVAILABLE)
    assert len(world.conns) == 2 and world.stored == 0


def test_a_failure_at_the_insert_is_not_retried(memory_ports):
    world = World(memory_ports, plan={0: ("store", "put", "drop")})
    response = ask(client_for(world))
    assert (response.status_code, response.json()) == (503, UNAVAILABLE)
    assert world.put_attempts == 1 and len(world.conns) == 1


def test_a_failure_after_the_insert_is_not_retried_and_the_next_request_reconnects(memory_ports):
    world = World(memory_ports, plan={0: ("ports", "provision_text", "drop")})
    client = client_for(world)
    response = ask(client)
    assert (response.status_code, response.json()) == (503, UNAVAILABLE)
    assert world.stored == 1 and len(world.conns) == 1
    assert ask(client).status_code == 200 and len(world.conns) == 2


def test_an_error_on_a_live_connection_is_not_retried(memory_ports):
    """One attempt only: a retry on the same live connection would reach `facts` a second time
    without opening a new connection, so the connection count alone cannot show it."""
    world = World(memory_ports, plan={0: ("ports", "facts", "live")})
    response = ask(client_for(world))
    assert (response.status_code, response.json()) == (503, UNAVAILABLE)
    assert world.failed_calls == 1
    assert len(world.conns) == 1 and not world.conns[0].closed


def test_a_failed_connect_answers_503_and_the_next_request_connects_again(memory_ports):
    world = World(memory_ports, connect_fails=1)
    client = client_for(world)
    response = ask(client)
    assert (response.status_code, response.json()) == (503, UNAVAILABLE)
    assert ask(client).status_code == 200 and len(world.conns) == 1


def test_a_trace_read_on_a_dropped_connection_reconnects(memory_ports):
    world = World(memory_ports)
    client = client_for(world)
    trace_id = ask(client).json()["trace_id"]
    world.conns[0].closed = world.conns[0].broken = True  # the pooler dropped it while idle
    response = client.get(f"/api/trace/{trace_id}")
    assert response.status_code == 200 and len(world.conns) == 2


@pytest.mark.parametrize("plan", [{0: ("ports", "facts", "drop"), 1: ("ports", "facts", "drop")},
                                  {0: ("ports", "facts", "live")}, {0: ("store", "put", "drop")}])
def test_no_503_body_or_log_line_holds_the_url(memory_ports, caplog, plan):
    caplog.set_level(logging.DEBUG)
    response = ask(client_for(World(memory_ports, plan=plan)))
    assert response.status_code == 503
    assert MARKER not in response.text and MARKER not in caplog.text


def test_the_module_app_never_echoes_a_planted_url(monkeypatch, caplog):
    from jurisengine.web import deployed

    caplog.set_level(logging.DEBUG)

    def refuse(url, **kw):
        raise psycopg.OperationalError(f"connection to server at {url} failed")
    monkeypatch.setenv("JRAG_DATABASE_URL", PLANTED)
    monkeypatch.setattr(psycopg, "connect", refuse)
    response = ask(TestClient(deployed.app))
    assert (response.status_code, response.json()) == (503, UNAVAILABLE)
    assert MARKER not in response.text and MARKER not in caplog.text
