"""Concept scope rows (DESIGN 5.18 item 2): for a topic with no cell in a jurisdiction, the statute
or regulation that governs it there, read from the official source on `read_date`, and the term
that instrument uses. A row never supplies text and never routes a question; it only lets the
refusal name the governing instrument (NOT_COVERED, rule 3). Read from
data/terms/concept_scope.csv, a data file as the term rows are."""
import csv
from dataclasses import dataclass, fields
from pathlib import Path

CONCEPTS_FILE = Path(__file__).resolve().parents[3] / "data" / "terms" / "concept_scope.csv"


@dataclass(frozen=True)
class ConceptScope:
    topic: str
    jurisdiction: str
    citation: str
    url: str
    read_date: str
    term: str
    lang: str


COLUMNS = tuple(f.name for f in fields(ConceptScope))


def load_concept_scope(path: Path = CONCEPTS_FILE) -> tuple[ConceptScope, ...]:
    """Every row, in file order; the header must be exactly the ConceptScope columns."""
    with Path(path).open(encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        if tuple(reader.fieldnames or ()) != COLUMNS:
            raise ValueError(f"{path}: header must be {','.join(COLUMNS)}")
        return tuple(ConceptScope(**row) for row in reader)


def rows_for(rows, topic: str, jurisdiction: str) -> list[ConceptScope]:
    """The rows of one topic in one jurisdiction, in file order."""
    return [r for r in rows if r.topic == topic and r.jurisdiction == jurisdiction]
