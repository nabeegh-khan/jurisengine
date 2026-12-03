"""check_cells (DESIGN section 4, check 1)."""
from collections import defaultdict
from datetime import date

from .common import Snapshot, in_force_on, rows


def check_cells(snapshot: Snapshot, as_of: date) -> list[str]:
    sections = {s["id"]: s for s in rows(snapshot, "section")}
    links = defaultdict(list)
    for link in rows(snapshot, "topic_cell_section"):
        links[(link["topic"], link["jurisdiction"])].append(link["section_id"])
    problems: list[str] = []
    for cell in rows(snapshot, "topic_cell"):
        key = (cell["topic"], cell["jurisdiction"])
        name = f"{cell['topic']}/{cell['jurisdiction']}"
        problems += _status_problems(name, cell["status"], links[key])
        for sid in links[key]:
            problems += _section_problems(name, cell["jurisdiction"], sid, sections, as_of)
    return problems


def _status_problems(name: str, status: str, section_ids: list[str]) -> list[str]:
    if status == "not_applicable" and section_ids:
        return [f"{name}: not_applicable cell has {len(section_ids)} section(s)"]
    if status == "confirmed" and not section_ids:
        return [f"{name}: confirmed cell has no section"]
    return []


def _section_problems(name, jurisdiction, sid, sections, as_of) -> list[str]:
    section = sections.get(sid)
    if section is None:
        return [f"{name}: section {sid} does not exist"]
    if section["jurisdiction"] != jurisdiction:
        return [f"{name}: section {sid} belongs to {section['jurisdiction']}"]
    if not in_force_on(section, as_of):
        return [f"{name}: section {sid} is not in force on {as_of.isoformat()}"]
    return []
