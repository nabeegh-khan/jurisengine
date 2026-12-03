"""What the metrics read: questions, sections, expectations, and run results."""
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date
from typing import Any

from ..checks.common import Snapshot, in_force_on, rows

UNRESOLVED = "JURISDICTION_UNRESOLVED"


@dataclass(frozen=True)
class Result:
    question: dict[str, Any]
    response: dict[str, Any]
    as_of: date

    @property
    def cited_ids(self) -> list[str]:
        return [c["section_id"] for c in self.response.get("citations") or []]


@dataclass(frozen=True)
class Score:
    value: float | int | None
    n: int
    threshold: float | None = None
    hard: bool = False
    passed: bool = True


@dataclass
class Context:
    sections: dict[str, dict] = field(default_factory=dict)
    questions: dict[str, dict] = field(default_factory=dict)
    expected: dict[str, set[str]] = field(default_factory=dict)
    errors: dict[str, list[dict]] = field(default_factory=dict)

    @classmethod
    def from_snapshot(cls, snapshot: Snapshot) -> "Context":
        expected: dict[str, set[str]] = defaultdict(set)
        for link in rows(snapshot, "question_section"):
            expected[link["question_id"]].add(link["section_id"])
        errors: dict[str, list[dict]] = defaultdict(list)
        for case in rows(snapshot, "error_case"):
            errors[case["question_id"]].append(dict(case))
        return cls(
            sections={s["id"]: dict(s) for s in rows(snapshot, "section")},
            questions={q["id"]: dict(q) for q in rows(snapshot, "question")},
            expected=dict(expected), errors=dict(errors))

    def jurisdiction_of(self, section_id: str) -> str | None:
        section = self.sections.get(section_id)
        return section["jurisdiction"] if section else None

    def resolves(self, section_id: str, jurisdiction: str | None, as_of: date) -> bool:
        """Exists, belongs to `jurisdiction` and is in force on `as_of` (D3)."""
        section = self.sections.get(section_id)
        return (section is not None and section["jurisdiction"] == jurisdiction
                and in_force_on(section, as_of))
