"""Corpus vectors into a database that is already loaded (DESIGN 5.33): the checks made before
anything is written, and the batched, idempotent write."""
from collections.abc import Iterable, Iterator

from ..service.embedding import DIMENSION
from .seed import LoadError

LANG = "en"
BATCH = 200
_SHOWN = 5  # IDs named in a mismatch message

_COLUMN_SQL = ("SELECT format_type(a.atttypid, a.atttypmod) FROM pg_attribute a "
               "WHERE a.attrelid = 'section_text'::regclass AND a.attname = 'embedding' "
               "AND NOT a.attisdropped")
_IDS_SQL = "SELECT section_id FROM section_text WHERE lang = %s AND text <> ''"
# Only rows whose stored value differs are written, so a second run changes nothing.
_WRITE_SQL = ("UPDATE section_text AS t SET embedding = v.e::vector "
              "FROM unnest(%s::text[], %s::text[]) AS v(id, e) "
              "WHERE t.section_id = v.id AND t.lang = %s AND t.embedding IS DISTINCT FROM v.e::vector")


def check_column(conn) -> None:
    """LoadError unless section_text.embedding is vector(DIMENSION)."""
    row = conn.execute(_COLUMN_SQL).fetchone()
    found = row[0] if row else "missing"
    if found.rsplit(".", 1)[-1] != f"vector({DIMENSION})":  # schema-qualified or not
        raise LoadError(f"section_text.embedding is {found}, not vector({DIMENSION}): "
                        "apply db/migrations/0002_embedding_dimension.sql first")


def check_ids(conn, ids: set[str], lang: str = LANG) -> int:
    """The file's IDs must be exactly the database's provisions with text; returns their count."""
    stored = {row[0] for row in conn.execute(_IDS_SQL, (lang,))}
    missing, extra = sorted(stored - ids), sorted(ids - stored)
    if missing or extra:
        parts = []
        if missing:
            parts.append(f"{len(missing)} database provision(s) missing from the file ({_head(missing)})")
        if extra:
            parts.append(f"{len(extra)} file ID(s) not in the database ({_head(extra)})")
        raise LoadError("; ".join(parts) + ": the vectors are for a different corpus")
    return len(stored)


def batches(items: list, size: int) -> Iterator[list]:
    for start in range(0, len(items), size):
        yield items[start:start + size]


def write_vectors(conn, vectors: dict[str, list[float]], lang: str = LANG,
                  batch_size: int = BATCH) -> tuple[int, int]:
    """(written, already stored). Each batch is one transaction; a failing batch is rolled back
    and its error raised, leaving earlier batches committed."""
    written = 0
    for chunk in batches(sorted(vectors), batch_size):
        literals = [_literal(vectors[sid]) for sid in chunk]
        with conn.transaction():
            written += conn.execute(_WRITE_SQL, (chunk, literals, lang)).rowcount
    return written, len(vectors) - written


def _literal(vector: Iterable[float]) -> str:
    return "[" + ",".join(repr(float(x)) for x in vector) + "]"


def _head(ids: list[str]) -> str:
    return ", ".join(ids[:_SHOWN]) + (", ..." if len(ids) > _SHOWN else "")
