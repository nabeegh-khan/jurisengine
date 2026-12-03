"""check_licences (DESIGN section 4, check 5; D8)."""
from .common import Snapshot, blank, rows

REQUIRED = ("licence", "source_url", "read_date", "scope_citation", "scope_url")


def check_licences(snapshot: Snapshot) -> list[str]:
    instruments = {i["id"]: i for i in rows(snapshot, "instrument")}
    problems: list[str] = []
    for section in rows(snapshot, "section"):
        inst = instruments.get(section["instrument_id"])
        if inst is not None and inst["ingest_status"] != "ingested":
            problems.append(f"section {section['id']}: instrument {inst['id']} "
                            f"is {inst['ingest_status']}")
    ingested = {i["jurisdiction"] for i in instruments.values()
                if i["ingest_status"] == "ingested"}
    for cell in rows(snapshot, "topic_cell"):
        if cell["jurisdiction"] not in ingested:
            problems.append(f"topic cell {cell['topic']}/{cell['jurisdiction']}: "
                            f"no instrument of {cell['jurisdiction']} is ingested")
    for inst in instruments.values():
        problems += [f"instrument {inst['id']}: missing {field}"
                     for field in REQUIRED if blank(inst.get(field))]
    return problems
