"""Read an employment-event file into Facts per worker and employer (DESIGN 5.9, beat 0).

The column names are ours (section 3.1). A file with other headers is read through a JSON
map {their header: our column}, kept outside the repository with the file itself. Every
location_jurisdiction must be one of our 14 codes; any other value is an input error naming
the file line (never a cell), so a file in another coding never lands silently in a count."""
import csv
import json
from collections import defaultdict
from datetime import date
from pathlib import Path

from ..reference import JURISDICTIONS
from ..service.facts import Employment, Facts

COLUMNS = ("event_id", "worker_id", "employer_id", "location_id", "location_jurisdiction", "kind",
           "federal_work", "hired_in", "effective_from", "effective_to")
CODES = frozenset(j["code"] for j in JURISDICTIONS)
_FLAGS = {"true": True, "false": False, "": None}

Worker = tuple[str, str]  # (worker_id, employer_id)


def read_events(path: Path, columns: Path | None = None) -> dict[Worker, Facts]:
    rename = _column_map(columns)
    # utf-8-sig: Excel's "CSV UTF-8" and PowerShell 5.1 write a byte order mark
    with Path(path).open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        _check_headers([rename.get(h, h) for h in reader.fieldnames or ()])
        grouped: dict[Worker, list[Employment]] = defaultdict(list)
        for raw in reader:
            try:
                row = _row(raw, rename)
                grouped[(row["worker_id"], row["employer_id"])].append(_employment(row))
            except ValueError as error:  # the line number only: a real file's cells never reach stderr (5.9)
                raise ValueError(f"events file line {reader.line_num}: {error}") from None
    return {worker: Facts(tuple(rows), (), ()) for worker, rows in grouped.items()}


def _check_headers(headers: list[str]) -> None:
    doubled = sorted({h for h in headers if headers.count(h) > 1 and h in COLUMNS})
    if doubled:
        raise ValueError(f"events file: column(s) {', '.join(doubled)} given twice (check the columns map)")
    missing = [c for c in COLUMNS if c not in headers]
    if missing:
        raise ValueError(f"events file: missing column(s) {', '.join(missing)}")


def _column_map(columns: Path | None) -> dict[str, str]:
    if columns is None:
        return {}
    rename = json.loads(Path(columns).read_text(encoding="utf-8-sig"))
    if not isinstance(rename, dict) or not all(isinstance(v, str) for v in rename.values()):
        raise ValueError("columns file: must be a JSON object {their header: our column}")
    unknown = sorted(v for v in rename.values() if v not in COLUMNS)
    if unknown:
        raise ValueError(f"columns file: {', '.join(unknown)} is not one of our columns")
    if len(set(rename.values())) != len(rename):
        raise ValueError("columns file: two headers map to the same column")
    return rename


def _row(raw: dict, rename: dict[str, str]) -> dict[str, str]:
    if None in raw:  # csv.DictReader puts surplus fields under the key None
        raise ValueError("more fields than headers")
    return {rename.get(k, k): (v or "").strip() for k, v in raw.items() if k is not None}


def _employment(row: dict[str, str]) -> Employment:
    if row["location_jurisdiction"] not in CODES:
        raise ValueError("location_jurisdiction is not one of the 14 codes (CA, CA-ON, ...)")
    if row["hired_in"] and row["hired_in"] not in CODES:  # the BC rule reads hired_in (5.1)
        raise ValueError("hired_in is not one of the 14 codes")
    flag = row["federal_work"].lower()
    if flag not in _FLAGS:
        raise ValueError("federal_work must be true, false or empty")
    try:
        start = date.fromisoformat(row["effective_from"])
        end = date.fromisoformat(row["effective_to"]) if row["effective_to"] else None
    except ValueError:
        raise ValueError("effective_from and effective_to must be ISO dates (YYYY-MM-DD)") from None
    return Employment(row["location_jurisdiction"], _FLAGS[flag], row["hired_in"] or None, start, end)
