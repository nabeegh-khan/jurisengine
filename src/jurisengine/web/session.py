"""How the page reaches its ports and trace store (DESIGN 5.10). A session runs one unit of work,
`work(ports, store)`, under one lock, so a shared connection is never used by two requests at once
(the page serves one presenter, not traffic). The deployed session is `held.HeldSession`."""
import threading
from collections.abc import Callable
from typing import Any


class FixedSession:
    """Ports and a store the caller has already opened: the memory adapter, tests, local runs."""

    def __init__(self, ports, store) -> None:
        self._ports, self._store = ports, store
        self._lock = threading.Lock()

    def run(self, work: Callable[[Any, Any], Any]) -> Any:
        with self._lock:
            return work(self._ports, self._store)
