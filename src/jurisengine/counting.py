"""Helpers shared by the ablation (DESIGN 6.2) and the simulation runner (6.3): question-set
rows and the section-id checks both count with. Outside the harness package, so the
simulation runner can use them without importing the harness."""
import csv
from datetime import date
from pathlib import Path

REQUIRED = {"question.csv": {"id", "text", "person_id", "employer_id", "jurisdiction", "expected",
                             "expected_reason"},
            "question_section.csv": {"question_id", "section_id"}}


def read_rows(path: Path) -> list[dict]:
    """Rows of a question-set CSV; a missing column is an input error (ValueError, exit 2)."""
    with Path(path).open(encoding="utf-8") as f:
        reader = csv.DictReader(f)
        missing = REQUIRED.get(Path(path).name, set()) - set(reader.fieldnames or ())
        if missing:
            raise ValueError(f"{path}: missing column(s) {', '.join(sorted(missing))}")
        return list(reader)


def jurisdiction_of(ports, section_id: str) -> str | None:
    """None for an unknown id, which then counts as foreign (trace ids come from the corpus)."""
    ref = ports.lookup(section_id)
    return ref.jurisdiction if ref else None


def resolves(ports, section_id: str, jurisdiction: str | None, as_of: date) -> bool:
    """The 6.1 rule: the id exists, is in the given jurisdiction and is in force on as_of."""
    ref = ports.lookup(section_id)
    return (ref is not None and ref.jurisdiction == jurisdiction and ref.in_force_from <= as_of
            and (ref.in_force_to is None or as_of < ref.in_force_to))
