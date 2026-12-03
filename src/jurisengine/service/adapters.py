"""Choose the storage adapter for the command line (DESIGN 5.4, D9, D11).

`memory` builds the in-memory adapter from fixture and seed files; `postgres`
connects to the database named only by the environment variable
JRAG_DATABASE_URL, never by an argument, so the string stays out of shell
history and process lists."""
import os
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from ..dbconnect import ENV
from .memory_ports import MemoryPorts

ADAPTERS = ("memory", "postgres")


@contextmanager
def open_ports(adapter: str, fixtures: Path | None, seed: Path, lang: str, retrieval: str = "keyword",
               embeddings: Path | None = None) -> Iterator:
    """The adapter; wrapped for hybrid retrieval when `retrieval` is `hybrid` (DESIGN 5.33)."""
    if embeddings is not None and adapter != "memory":
        raise ValueError("--embeddings is for --adapter memory; the database holds its own vectors")
    if retrieval != "hybrid":
        embeddings = None  # keyword retrieval never reads the vectors file
    with _plain(adapter, fixtures, seed, lang, embeddings) as ports:
        yield _with_retrieval(ports, retrieval)


def _with_retrieval(ports, retrieval: str):
    if retrieval == "keyword":
        return ports
    if retrieval != "hybrid":
        raise ValueError(f"unknown retrieval: {retrieval}")
    from .embedding import from_env
    from .hybrid import HybridPorts
    return HybridPorts(ports, from_env())


@contextmanager
def _plain(adapter: str, fixtures: Path | None, seed: Path, lang: str, embeddings: Path | None) -> Iterator:
    if adapter == "memory":
        if fixtures is None:
            raise ValueError("--fixtures is required with --adapter memory")
        vectors = None
        if embeddings is not None:
            from ..embed import read_vectors
            vectors = read_vectors(embeddings, lang)
        yield MemoryPorts.from_files(sorted(fixtures.glob("*.txt")), seed, lang, vectors=vectors)
        return
    if adapter != "postgres":
        raise ValueError(f"unknown adapter: {adapter}")
    if not os.environ.get(ENV):
        raise ValueError(f"set {ENV} to use --adapter postgres")
    from ..dbconnect import connect
    from .pg_ports import PgPorts

    with connect() as conn:
        yield PgPorts(conn, lang)
