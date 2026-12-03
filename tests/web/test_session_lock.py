"""DESIGN 5.12 "Connection" and 5.10: one request at a time inside the database work, on both
sessions, and no connection left open and unreferenced when the work or the parts fail. Fakes
only; no database."""
import threading

import pytest

from jurisengine.web.held import HeldSession
from jurisengine.web.session import FixedSession

WAIT_S = 0.5  # how long the first request waits inside the work for a second one to arrive


class FakeConn:
    def __init__(self) -> None:
        self.closed = self.broken = False
        self.close_calls = 0

    def close(self) -> None:
        self.close_calls += 1
        self.closed = True


class Opened:
    """A connect function that records every connection it opens."""

    def __init__(self) -> None:
        self.conns: list[FakeConn] = []

    def __call__(self) -> FakeConn:
        self.conns.append(FakeConn())
        return self.conns[-1]


class Overlap:
    """Database work that blocks until a second request is inside it too, or WAIT_S passes; the
    peak count of requests inside it at once is what a missing lock shows."""

    def __init__(self) -> None:
        self._guard, self._both_inside = threading.Lock(), threading.Event()
        self.inside = self.peak = 0

    def work(self, ports, store) -> None:
        with self._guard:
            self.inside += 1
            self.peak = max(self.peak, self.inside)
            if self.inside == 2:
                self._both_inside.set()
        self._both_inside.wait(WAIT_S)
        with self._guard:
            self.inside -= 1


def sessions():
    return {"held": HeldSession(Opened(), lambda conn: (None, None)), "fixed": FixedSession(None, None)}


@pytest.mark.parametrize("kind", ["held", "fixed"])
def test_two_requests_are_never_inside_the_database_work_at_once(kind):
    session, overlap = sessions()[kind], Overlap()
    threads = [threading.Thread(target=session.run, args=(overlap.work,)) for _ in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=10)
    assert not any(thread.is_alive() for thread in threads)
    assert overlap.peak == 1


def test_a_non_database_error_in_the_work_keeps_the_fresh_connection_for_the_next_request():
    """The error reaches the caller; the connection it opened stays held and is reused, so none
    is left open with no reference to it."""
    opened = Opened()
    session = HeldSession(opened, lambda conn: (None, None))

    def broken(ports, store):
        raise ValueError("a bug in the work, not the database")
    with pytest.raises(ValueError):
        session.run(broken)
    session.run(lambda ports, store: None)
    assert len(opened.conns) == 1 and not opened.conns[0].closed


def test_a_failure_building_the_parts_closes_the_fresh_connection():
    """`parts` reads files (the topic rules) after the connect; if it fails, the connection it
    was given is closed rather than dropped open."""
    opened = Opened()

    def parts(conn):
        raise FileNotFoundError("topic rules missing")
    session = HeldSession(opened, parts)
    with pytest.raises(FileNotFoundError):
        session.run(lambda ports, store: None)
    assert len(opened.conns) == 1 and opened.conns[0].closed


def test_a_dead_connection_is_closed_when_it_is_replaced():
    """A connection the pooler broke is closed by the session, not left to the garbage
    collector, when the next request opens a new one."""
    opened = Opened()
    session = HeldSession(opened, lambda conn: (None, None))
    session.run(lambda ports, store: None)
    opened.conns[0].broken = True  # lost, not closed cleanly
    session.run(lambda ports, store: None)
    assert len(opened.conns) == 2 and opened.conns[0].close_calls == 1


def test_an_error_closing_the_dead_connection_does_not_fail_the_request():
    opened = Opened()
    session = HeldSession(opened, lambda conn: (None, None))
    session.run(lambda ports, store: None)
    dead = opened.conns[0]
    dead.closed = dead.broken = True

    def refuse():
        dead.close_calls += 1
        raise OSError("socket already gone")
    dead.close = refuse
    assert session.run(lambda ports, store: "answered") == "answered"
    assert len(opened.conns) == 2 and dead.close_calls == 1
