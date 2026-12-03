"""check_events (DESIGN section 4, check 3). Intervals are [from, to)."""
from collections import defaultdict
from datetime import date
from itertools import combinations

from .common import Row, Snapshot, rows

RESIDENCE_KINDS = ("residence", "domicile")


def check_events(snapshot: Snapshot) -> list[str]:
    events = list(rows(snapshot, "employment_event"))
    known = {j["code"] for j in rows(snapshot, "jurisdiction")} or None
    return (_overlap_problems(events)
            + _location_problems(rows(snapshot, "location"), events, known)
            + _residence_problems(rows(snapshot, "person_residence"), events))


def _overlaps(a: Row, b: Row, start: str, end: str) -> bool:
    a_end, b_end = a[end] or date.max, b[end] or date.max
    return a[start] < b_end and b[start] < a_end


def _covers(row: Row, day: date, start: str, end: str) -> bool:
    return row[start] <= day and (row[end] is None or day < row[end])


def _overlap_problems(events: list[Row]) -> list[str]:
    groups = defaultdict(list)
    for event in events:
        groups[(event["person_id"], event["employer_id"], event["location_id"])].append(event)
    problems = []
    for (person, employer, location), group in groups.items():
        for a, b in combinations(group, 2):
            if _overlaps(a, b, "effective_from", "effective_to"):
                problems.append(f"events {a['id']} and {b['id']} overlap for "
                                f"{person}/{employer}/{location}")
    return problems


def _location_problems(locations, events: list[Row], known: set[str] | None) -> list[str]:
    by_id = defaultdict(list)
    for loc in locations:
        by_id[loc["id"]].append(loc)
    problems = []
    for lid, listed in by_id.items():
        problems += _jurisdiction_problems(lid, [loc.get("jurisdiction") for loc in listed], known)
    for event in events:
        if event["location_id"] not in by_id:
            problems.append(f"event {event['id']}: location {event['location_id']} does not exist")
            continue
        problems += _event_in_location(event, by_id[event["location_id"]][0])
    return problems


def _jurisdiction_problems(lid: str, codes: list, known: set[str] | None) -> list[str]:
    """Exactly one jurisdiction per location, and a known one."""
    if any(c in (None, "") for c in codes):
        return [f"location {lid}: no jurisdiction"]
    distinct = sorted(set(codes))
    if len(distinct) > 1:
        return [f"location {lid}: {len(distinct)} jurisdictions ({', '.join(distinct)})"]
    if known is not None and distinct[0] not in known:
        return [f"location {lid}: unknown jurisdiction {distinct[0]}"]
    return []


def _event_in_location(event: Row, loc: Row) -> list[str]:
    problems = []
    if event["effective_from"] < loc["exists_from"]:
        problems.append(f"event {event['id']}: starts before location {loc['id']} exists "
                        f"({loc['exists_from'].isoformat()})")
    loc_end = loc.get("exists_to")
    if loc_end is not None and (event["effective_to"] is None or event["effective_to"] > loc_end):
        problems.append(f"event {event['id']}: runs past location {loc['id']}'s end "
                        f"({loc_end.isoformat()})")
    return problems


def _residence_problems(residences, events: list[Row]) -> list[str]:
    problems = []
    for event in events:
        start = event["effective_from"]
        for kind in RESIDENCE_KINDS:
            if not any(r["person_id"] == event["person_id"] and r["kind"] == kind
                       and _covers(r, start, "effective_from", "effective_to")
                       for r in residences):
                problems.append(f"event {event['id']}: no {kind} record for "
                                f"{event['person_id']} on {start.isoformat()}")
    return problems
