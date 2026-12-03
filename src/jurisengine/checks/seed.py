"""Read seed CSV files (data/seed/<table>.csv) into a check snapshot.

Format agreed with the seed-data track: UTF-8, header row of DESIGN 3.1 column
names, ISO dates, true/false, empty field = NULL. Reference tables
(jurisdiction, reason_code, scope_rule) come from the schema, not seed files.
"""
import csv
from datetime import date
from pathlib import Path

COLUMNS = {  # DESIGN 3.1
    "instrument": ("id", "jurisdiction", "title", "short_cite", "kind", "consolidation_date",
                   "source_url", "licence", "ingest_status", "read_date", "read_method",
                   "scope_rule", "scope_citation", "scope_url"),
    "topic_cell": ("topic", "jurisdiction", "status"),
    "topic_cell_section": ("topic", "jurisdiction", "section_id"),
    "person": ("id",),
    "person_residence": ("person_id", "jurisdiction", "kind", "effective_from", "effective_to"),
    "employer": ("id",),
    "employer_presence": ("employer_id", "jurisdiction", "kind", "effective_from", "effective_to"),
    "location": ("id", "jurisdiction", "exists_from", "exists_to"),
    "employment_event": ("id", "person_id", "employer_id", "location_id", "kind", "federal_work",
                         "hired_in", "effective_from", "effective_to"),
    "question": ("id", "text", "lang", "tier", "person_id", "employer_id", "jurisdiction", "topic",
                 "expected", "expected_reason", "probe_pair"),
    "question_section": ("question_id", "jurisdiction", "section_id"),
    "question_scope": ("question_id", "instrument_id"),
    "error_case": ("id", "instrument_id", "question_id", "wrong_value", "correct_value",
                   "failure_class"),
}
SEED_TABLES = tuple(COLUMNS)
DATE_COLUMNS = {"effective_from", "effective_to", "exists_from", "exists_to",
                "in_force_from", "in_force_to", "read_date", "consolidation_date"}
BOOL_COLUMNS = {"federal_work"}
INT_COLUMNS = {"tier"}


class SeedError(ValueError):
    """A seed file breaks the agreed format."""


def read_seed_dir(path: Path) -> dict[str, list[dict]]:
    snapshot: dict[str, list[dict]] = {}
    for file in sorted(Path(path).glob("*.csv")):
        if file.stem not in SEED_TABLES:
            raise SeedError(f"{file.name}: not a seed table ({', '.join(SEED_TABLES)})")
        snapshot[file.stem] = _read_table(file)
    return snapshot


def _read_table(file: Path) -> list[dict]:
    with file.open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.reader(handle)
        header = next(reader, [])
        _check_header(file, header)
        out = []
        for line, values in enumerate(reader, start=2):
            if len(values) != len(header):
                raise SeedError(f"{file.name} line {line}: {len(values)} fields, "
                                f"expected {len(header)}")
            out.append(_typed(dict(zip(header, values)), file.name, line))
        return out


def _check_header(file: Path, header: list[str]) -> None:
    expected = set(COLUMNS[file.stem])
    missing = sorted(expected - set(header))
    unknown = sorted(set(header) - expected)
    repeated = sorted({c for c in header if header.count(c) > 1})
    if repeated:
        raise SeedError(f"{file.name}: header repeats {', '.join(repeated)}")
    parts = []
    if missing:
        parts.append(f"missing {', '.join(missing)}")
    if unknown:
        parts.append(f"unknown {', '.join(unknown)}")
    if parts:
        raise SeedError(f"{file.name}: header {'; '.join(parts)}")


def _typed(row: dict[str, str], name: str, line: int) -> dict:
    out = {}
    for column, raw in row.items():
        try:
            out[column] = _value(column, raw)
        except ValueError:
            raise SeedError(f"{name} line {line}: {column} = {raw!r}") from None
    return out


def _value(column: str, raw: str):
    if raw == "":
        return None
    if column in DATE_COLUMNS:
        return date.fromisoformat(raw)
    if column in BOOL_COLUMNS:
        if raw not in ("true", "false"):
            raise ValueError(raw)
        return raw == "true"
    if column in INT_COLUMNS:
        return int(raw)
    return raw
