"""check_corpus (DESIGN section 4, check 7): each ingested instrument's stored provisions against
its section list (data/corpus/sections/<instrument>.txt): parity of section numbers both ways,
exclusions, commencement provisions, headings, in-force dates and orphans."""
from collections.abc import Mapping, Sequence

from .common import Row, Snapshot, blank, rows
from .section_lists import SectionList

Lists = Mapping[str, SectionList]


def check_corpus(snapshot: Snapshot, lists: Lists) -> list[str]:
    sections = rows(snapshot, "section")
    ingested = _ingested(snapshot)
    problems = _coverage(ingested, lists)
    for inst in sorted(ingested & set(lists)):
        mine = [s for s in sections if s["instrument_id"] == inst]
        problems += _parity(inst, mine, lists[inst]) + _exclusions(inst, mine, lists[inst]) \
            + _commencements(inst, mine, lists[inst])
    owners = {s["id"]: s["instrument_id"] for s in sections}
    for section in sections:
        problems += _heading(section) + _in_force(section) + _orphan(section, owners)
    return problems


def _ingested(snapshot: Snapshot) -> set[str]:
    return {i["id"] for i in rows(snapshot, "instrument") if i["ingest_status"] == "ingested"}


def _coverage(ingested: set[str], lists: Lists) -> list[str]:
    """Every ingested instrument has a list, and every list names an ingested instrument."""
    return ([f"instrument {i}: ingested but has no section list" for i in sorted(ingested - set(lists))]
            + [f"section list {i}: instrument is not ingested" for i in sorted(set(lists) - ingested)])


def _section_numbers(mine: Sequence[Row]) -> set[str]:
    return {s["number"] for s in mine if s["level"] == "section"}


def _parity(inst: str, mine: Sequence[Row], listed: SectionList) -> list[str]:
    stored, numbers = _section_numbers(mine), set(listed.numbers)
    return ([f"instrument {inst}: section {n} is stored but not in the section list"
             for n in sorted(stored - numbers)]
            + [f"instrument {inst}: section {n} is listed but not stored" for n in sorted(numbers - stored)])


def _exclusions(inst: str, mine: Sequence[Row], listed: SectionList) -> list[str]:
    stored = _section_numbers(mine)
    return ([f"instrument {inst}: section {n} is both listed and excluded"
             for n in sorted(set(listed.numbers) & set(listed.excluded))]
            + [f"instrument {inst}: excluded section {n} is stored"
               for n in sorted(set(listed.excluded) & stored)])


def _commencements(inst: str, mine: Sequence[Row], listed: SectionList) -> list[str]:
    ids = {s["id"] for s in mine}
    return [f"instrument {inst}: commencement provision {i} is not stored"
            for i in listed.commencements if i not in ids]


def _heading(section: Row) -> list[str]:
    return [f"section {section['id']}: no heading"] if blank(section.get("heading")) else []


def _in_force(section: Row) -> list[str]:
    return [f"section {section['id']}: no in_force_from"] if section.get("in_force_from") is None else []


def _orphan(section: Row, owners: Mapping[str, str]) -> list[str]:
    """Below section level, the parent is a stored provision of the same instrument and the id
    is the parent's id followed by `(number)` (DESIGN 3.2)."""
    if section["level"] == "section":
        return []
    parent = section.get("parent_id")
    inst = section["instrument_id"]
    if parent is None or owners.get(parent) != inst:
        return [f"section {section['id']}: parent {parent} is not a stored provision of {inst}"]
    expected = f"{parent}({section['number']})"
    return [] if section["id"] == expected else [f"section {section['id']}: id is not {expected}"]
