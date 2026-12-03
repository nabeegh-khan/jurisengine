"""Read the integrity-check snapshot from Postgres (DESIGN 4, database mode, #25).

Same shape as the seed reader: table name -> rows keyed by DESIGN 3.1 column
names, with dates, booleans and integers as Python values (psycopg converts).
"""
from psycopg import sql
from psycopg.rows import dict_row

from .seed import SEED_TABLES

REFERENCE_TABLES = ("jurisdiction", "reason_code", "scope_rule")
TABLES = REFERENCE_TABLES + ("section",) + SEED_TABLES  # section_text: no check reads it
REQUIRED_ROWS = ("jurisdiction", "reason_code")  # the schema seeds both; empty means hidden rows


class DatabaseSnapshotError(RuntimeError):
    """The database showed none of the rows the schema seeds (wrong role, RLS or search_path)."""


def read_db_snapshot(conn) -> dict[str, list[dict]]:
    with conn.cursor(row_factory=dict_row) as cur:
        snapshot = {table: _rows(cur, table) for table in TABLES}
    empty = [t for t in REQUIRED_ROWS if not snapshot[t]]
    if empty:
        raise DatabaseSnapshotError(f"no rows in {', '.join(empty)}: the schema seeds them, so this "
                                    "role cannot see them (row-level security or search_path)")
    return snapshot


def _rows(cur, table: str) -> list[dict]:
    cur.execute(sql.SQL("SELECT * FROM {}").format(sql.Identifier(table)))
    return list(cur.fetchall())
