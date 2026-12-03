"""Load seed CSVs (data/seed/<table>.csv) with COPY, in foreign-key order.

Format agreed with the seed-data track: UTF-8, header row of DESIGN 3.1 column
names, ISO dates, true/false, empty field = NULL. Reference tables come from
db/schema.sql and are not seed files.
"""
import csv
from pathlib import Path

from psycopg import sql

SEED_ORDER = (
    "instrument", "topic_cell", "topic_cell_section", "person", "person_residence",
    "employer", "employer_presence", "location", "employment_event", "question",
    "question_section", "question_scope", "error_case",
)


class LoadError(ValueError):
    """A seed file does not match the schema."""


def _columns(conn, table: str) -> set[str]:
    rows = conn.execute(
        "SELECT column_name FROM information_schema.columns"
        " WHERE table_schema = current_schema() AND table_name = %s", (table,)).fetchall()
    return {r[0] for r in rows}


def _header(path: Path) -> list[str]:
    with path.open(encoding="utf-8-sig", newline="") as handle:  # tolerate a BOM
        return next(csv.reader(handle), [])


def _check_header(conn, table: str, path: Path) -> None:
    header = _header(path)
    if not header:
        raise LoadError(f"{path.name}: empty header row")
    repeated = sorted({c for c in header if header.count(c) > 1})
    if repeated:
        raise LoadError(f"{path.name}: header repeats {', '.join(repeated)}")
    unknown = [c for c in header if c not in _columns(conn, table)]
    if unknown:
        raise LoadError(f"{path.name}: unknown column {', '.join(unknown)}")


def _copy(conn, table: str, path: Path) -> None:
    header = _header(path)
    statement = sql.SQL("COPY {} ({}) FROM STDIN WITH (FORMAT csv, HEADER true)").format(
        sql.Identifier(table), sql.SQL(", ").join(map(sql.Identifier, header)))
    with conn.cursor() as cur, cur.copy(statement) as copy:
        copy.write(path.read_text(encoding="utf-8-sig").encode("utf-8"))


def load_seed(conn, seed_dir: Path) -> list[str]:
    """COPY every seed file present, in SEED_ORDER; return the tables loaded."""
    files = {p.stem: p for p in Path(seed_dir).glob("*.csv")}
    unknown = sorted(set(files) - set(SEED_ORDER))
    if unknown:
        raise LoadError(f"not seed tables: {', '.join(f + '.csv' for f in unknown)}")
    loaded = [t for t in SEED_ORDER if t in files]
    for table in loaded:  # every header is checked before any row is copied
        _check_header(conn, table, files[table])
    for table in loaded:
        _copy(conn, table, files[table])
    return loaded
