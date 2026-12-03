"""Which law applies to the record and whether its text covers the range (DESIGN 5.20, Input:
the existing resolver, 5.1 and 5.3, over the range; the consolidation window, 5.8, at both ends)."""
from datetime import date

from ..service.resolver import resolve
from .inputs import Record
from .refusal import Refusal


def resolve_record(record: Record, ports, covered: set[str]) -> str:
    """The resolved jurisdiction; refuses JURISDICTION_UNRESOLVED (with the resolver's clarify
    codes) or NOT_COVERED for a jurisdiction the period rules do not cover."""
    facts = record.facts if record.facts is not None else ports.facts(record.person_id, record.employer_id)
    resolution = resolve(facts, as_of=record.range_to, period_from=record.range_from)
    if resolution.jurisdiction is None:
        raise Refusal("JURISDICTION_UNRESOLVED", {"clarify": list(resolution.clarify),
                                                  "considered": list(resolution.considered)})
    if resolution.jurisdiction not in covered:
        raise Refusal("NOT_COVERED", {"subject": "period rules", "jurisdiction": resolution.jurisdiction,
                                      "reason": "no period rules for this jurisdiction"},
                      jurisdiction=resolution.jurisdiction)
    return resolution.jurisdiction


def check_window(record: Record, ports, jurisdiction: str) -> None:
    """Both ends of the range inside the consolidation window of an ingested instrument."""
    windows = [(i.window_from, i.window_to) for i in ports.instruments(jurisdiction)
               if i.ingest_status == "ingested" and i.window_from and i.window_to]
    for day in (record.range_from, record.range_to):
        if not any(start <= day <= end for start, end in windows):
            raise Refusal("OUTSIDE_CONSOLIDATION", {"date": day.isoformat(), "windows": _shown(windows)},
                          jurisdiction=jurisdiction)


def _shown(windows: list[tuple[date, date]]) -> list[str]:
    return [f"{start.isoformat()}/{end.isoformat()}" for start, end in windows]
