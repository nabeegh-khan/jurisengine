"""The deployed app's database connection (DESIGN 5.12, "Connection"). Opened on the first request
that needs it, never at import; held for the function instance's life; used by one request at a
time. A request that loses the connection before the trace insert reconnects once and runs again
from the start; any other database failure answers a fixed 503, so no answer is stored twice and
no error text (which can name the server) reaches the visitor."""
import contextlib
import logging
import threading
from collections.abc import Callable
from typing import Any

import psycopg

from ..dbconnect import DatabaseConnectError

log = logging.getLogger(__name__)


class Unavailable(Exception):
    """The database cannot serve this request; the app answers a fixed 503."""


def is_dead(conn) -> bool:
    """No connection yet, or one that is closed (psycopg 3.3.6: a broken connection is also
    closed; `broken` says it was not closed cleanly, as when the pooler drops it)."""
    return conn is None or conn.closed or conn.broken


def may_retry(conn, attempt: int, written: bool) -> bool:
    """Run again only after a first attempt that lost its connection before any insert."""
    return attempt == 0 and not written and is_dead(conn)


def unavailable(error: BaseException) -> Unavailable:
    """Log the error class only: psycopg messages can hold the host, the user or the URL (D11)."""
    log.warning("database unavailable (%s)", type(error).__name__)
    return Unavailable()


class _MarkingStore:
    """The trace store, noting an insert before it is sent: a failure at the insert may have
    stored the row, so it is not retried either."""

    def __init__(self, store) -> None:
        self._store, self.written = store, False

    def put(self, request, outcome):
        self.written = True
        return self._store.put(request, outcome)

    def get(self, trace_id):
        return self._store.get(trace_id)


class HeldSession:
    """`connect()` opens a connection; `parts(conn)` returns the (ports, store) over it."""

    def __init__(self, connect: Callable[[], Any], parts: Callable[[Any], tuple[Any, Any]]) -> None:
        self._connect, self._parts = connect, parts
        self._lock = threading.Lock()
        self._conn = self._ports = self._store = None

    def run(self, work: Callable[[Any, Any], Any]) -> Any:
        with self._lock:
            for attempt in (0, 1):
                ports, store = self._open()
                marking = _MarkingStore(store)
                try:
                    return work(ports, marking)
                except psycopg.Error as error:
                    if not may_retry(self._conn, attempt, marking.written):
                        raise unavailable(error) from None
                    log.info("database connection lost; reconnecting once")

    def _open(self) -> tuple[Any, Any]:
        """The held ports and store, connecting first when there is no live connection."""
        if is_dead(self._conn):
            self._discard()
            try:
                conn = self._connect()
            except (DatabaseConnectError, psycopg.Error) as error:
                raise unavailable(error) from None
            self._ports, self._store = self._parts_or_close(conn)
            self._conn = conn
        return self._ports, self._store

    def _discard(self) -> None:
        """Drop the dead connection, closing it rather than leaving it to the garbage collector;
        an error from close is ignored, since the connection is already lost."""
        dead, self._conn, self._ports, self._store = self._conn, None, None, None
        if dead is not None:
            with contextlib.suppress(Exception):
                dead.close()

    def _parts_or_close(self, conn) -> tuple[Any, Any]:
        """The parts over a fresh connection; if building them fails (they read files), the
        connection is closed before the error goes on, so it is never left open unreferenced."""
        try:
            return self._parts(conn)
        except BaseException:
            conn.close()
            raise
