"""Shared helpers for the integrity checks."""
from collections.abc import Mapping, Sequence
from datetime import date
from typing import Any

Row = Mapping[str, Any]
Snapshot = Mapping[str, Sequence[Row]]


def rows(snapshot: Snapshot, table: str) -> Sequence[Row]:
    """Rows of one table; a table absent from the snapshot has no rows."""
    return snapshot.get(table, ())


def in_force_on(row: Row, as_of: date) -> bool:
    """Same rule as the SQL function in_force_on (DESIGN D1)."""
    end = row.get("in_force_to")
    return row["in_force_from"] <= as_of and (end is None or as_of < end)


def blank(value: Any) -> bool:
    return value is None or (isinstance(value, str) and not value.strip())
