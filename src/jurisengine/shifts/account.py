"""The hours account and the hours attributed outside the range (DESIGN 5.21, After verifier passes
2 and 3).

Every shift piece has a home: a statutory day, or a window between two days. The account gives
the hours whose home is in the range, the hours in computed periods, the hours on dates no period
computed (gaps and refused segments, windows included), and the hours worked on the range's
calendar dates. Computed plus not computed equals the range. An exempt segment shows no hours:
only its dates and reason code."""
from datetime import date, timedelta

from ..period.sections import CITATION
from . import statday
from .statday import DAYS, MIDNIGHT

OUTSIDE = "outside the range; needs the full week's hours"
EXEMPT = "NOT_APPLICABLE"


def account(start: date, end: date, shells: list[dict], gaps: list[dict], pieces: list[dict]) -> dict:
    dates = _span(start, end)
    exempt = [s for s in shells if s["result"]["reason_code"] == EXEMPT]
    hidden = set().union(*(_span(_d(s["start"]), _d(s["end"])) for s in exempt))
    covered = _gap_dates(gaps, start, end) | {d for s in shells if s["result"]["status"] == "REFUSED"
                                              for d in _span(_d(s["start"]), _d(s["end"]))}
    kept = [p for p in pieces if not _touches(p, hidden)]
    return {"in_range": _sum(p for p in kept if _home_in(p, dates)),
            "computed": _round(sum(p["hours_worked"] for s in shells for p in s["result"]["periods"])),
            "not_computed": _sum(p for p in kept if _home_in(p, dates) and (p["home"] is None or p["home"] in covered)),
            "worked_in_range": _round(sum(_calendar_part(p, start, end) for p in kept)),
            "exempt": [{"start": s["start"], "end": s["end"], "reason_code": EXEMPT} for s in exempt]}


def outside(start: date, end: date, pieces: list[dict], clocks: dict) -> tuple[list[str], list[dict]]:
    """Notes for hours worked inside the range whose statutory day lies outside it, and the
    partial-week gaps of the weeks those days fall in."""
    found: dict[tuple[date, date], float] = {}
    for piece in pieces:
        home = piece["home"]
        if home is None or start <= home <= end:
            continue
        for day in _span(start, end):
            hours = _overlap(piece, day, day)
            if hours > 0:
                found[(day, home)] = found.get((day, home), 0.0) + hours
    notes, gaps = [], []
    for (worked, home), hours in sorted(found.items()):
        clock = clocks[home]
        cited = CITATION[DAYS[clock.place].section_id] if clock.place in DAYS else "no statutory day rule"
        notes.append(f"{_round(hours):g} hours worked on {worked.isoformat()} belong to {home.isoformat()} ({cited})")
        week = statday.week_of(home, clock.week_weekday or "sunday")
        gaps.append({"start": week.isoformat(), "end": (week + timedelta(6)).isoformat(), "kind": "partial_week",
                     "reason": OUTSIDE, "rows": []})
    return notes, gaps


def _home_in(piece: dict, dates: set[date]) -> bool:
    if piece["home"] is not None:
        return piece["home"] in dates
    return piece["after"] in dates or piece["after"] + timedelta(1) in dates


def _touches(piece: dict, hidden: set[date]) -> bool:
    if piece["home"] is not None:
        return piece["home"] in hidden
    return piece["after"] in hidden or piece["after"] + timedelta(1) in hidden


def _gap_dates(gaps: list[dict], start: date, end: date) -> set[date]:
    out: set[date] = set()
    for gap in gaps:
        first, last = max(_d(gap["start"]), start), min(_d(gap["end"]), end)
        out |= _span(first, last) if first <= last else set()
    return out


def _calendar_part(piece: dict, start: date, end: date) -> float:
    return _overlap(piece, start, end)


def _overlap(piece: dict, first: date, last: date) -> float:
    """Hours of the piece on local calendar dates first..last, in the piece's own zone."""
    low = max(piece["start"], statday.at(first, MIDNIGHT, piece["zone"]))
    high = min(piece["end"], statday.at(last + timedelta(1), MIDNIGHT, piece["zone"]))
    return max(0.0, (high - low).total_seconds() / 3600)


def _sum(pieces) -> float:
    return _round(sum((p["end"] - p["start"]).total_seconds() / 3600 for p in pieces))


def _round(value: float) -> float:
    return round(value, 6) + 0.0


def _span(first: date, last: date) -> set[date]:
    return {first + timedelta(n) for n in range((last - first).days + 1)}


def _d(text: str) -> date:
    return date.fromisoformat(text)
