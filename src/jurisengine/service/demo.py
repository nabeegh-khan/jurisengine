"""Demo scenes (DESIGN 5.2): fixed questions with expected outcomes, run
through the same pipeline and printout as the inspection command."""
import json
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from .generators import generator_named
from .pipeline import Outcome
from .validator import Lookup

EXPECT_KEYS = ("status", "jurisdiction", "reason_code")


@dataclass(frozen=True)
class Scene:
    id: str
    title: str
    question: str
    person: str | None
    employer: str | None
    jurisdiction: str | None
    generator: str
    expect: dict
    as_of: date


def load_scenes(path: Path) -> list[Scene]:
    return [parse_scene(raw) for raw in json.loads(Path(path).read_text(encoding="utf-8"))]


def parse_scene(raw: dict) -> Scene:
    missing = [k for k in ("id", "title", "question", "generator", "expect", "as_of") if k not in raw]
    if missing:
        raise ValueError(f"scene {raw.get('id', '?')}: missing {', '.join(missing)}")
    scene_id = raw["id"]
    person, employer, jurisdiction = raw.get("person"), raw.get("employer"), raw.get("jurisdiction")
    facts = bool(person and employer)
    if facts == bool(jurisdiction) or bool(person) != bool(employer):
        raise ValueError(f"scene {scene_id}: give person and employer, or jurisdiction")
    expect = raw["expect"]
    if set(expect) != set(EXPECT_KEYS):
        raise ValueError(f"scene {scene_id}: expect needs status, jurisdiction and reason_code")
    generator_named(raw["generator"])
    return Scene(scene_id, raw["title"], raw["question"], person, employer, jurisdiction,
                 raw["generator"], expect, date.fromisoformat(raw["as_of"]))


def check_scene(scene: Scene, outcome: Outcome, lookup: Lookup) -> list[str]:
    """What differs from the scene's expectation, plus any citation outside
    the answer's jurisdiction; [] means the scene ran as recorded."""
    got = {"status": outcome.status, "jurisdiction": outcome.jurisdiction, "reason_code": outcome.reason_code}
    problems = [f"{k} {got[k]}, expected {scene.expect[k]}" for k in EXPECT_KEYS if got[k] != scene.expect[k]]
    for citation in outcome.citations:
        ref = lookup(citation["section_id"])
        where = ref.jurisdiction if ref else "unknown"
        if where != outcome.jurisdiction:
            problems.append(f"cites {citation['section_id']} from {where}")
    return problems
