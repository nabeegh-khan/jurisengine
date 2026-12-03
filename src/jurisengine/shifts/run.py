"""Build one DESIGN 5.20 record per segment and combine the results (DESIGN 5.21).

The order: load and check Dataset D and the request; read every attribute in effect on each day;
split every shift into statutory days once for the whole range, each day on its own clock (After
verifier pass 2); cut the range where a weekly attribute changes and around every gap; per
segment, check exemptions first, then run `period.calculate` unchanged on the segment's daily
hours. The output lists each segment, then the combined totals, gaps, claim, notes, an hours
account (computed plus not computed equals every hour in the range) and the private trace."""
from datetime import date, timedelta
from pathlib import Path

from ..period import claim, exemption, notes, report
from ..period.calculate import calculate
from ..period.refusal import Refusal
from ..period.sections import quote
from . import account, allocate, dataset, messages, segments, statday, trace, versions

MARGIN = 2  # days of clocks beyond each end of the range, so a shift at an edge is placed by its own day
GAPS_NOTE = ("The required figure covers the computed periods only; the gaps and refused segments are not "
             "computed.")
SPLIT_NOTE = ("The engine split the shift records into statutory days (each day line cites its definition); "
              "each segment's daily hours are the record its 5.20 calculation takes as given.")
SHIFT_HOURS = ("Hours come from shift records, split by the engine at each statutory day (each day line cites "
               "its definition). No wage amounts: hours only.")
OUTSIDE = account.OUTSIDE


def run(folder: Path, raw: dict, ports, sections: Path | None = None) -> dict:
    """`folder` holds Dataset D; `sections` the corpus section lists with their SHA-256 headers."""
    try:
        data = dataset.load(Path(folder))
    except Refusal as refusal:
        return _refused_input(refusal)
    return run_dataset(data, raw, ports, sections)


def run_dataset(data: dataset.Dataset, raw: dict, ports, sections: Path | None = None) -> dict:
    try:
        ask = dataset.request(raw, data)
    except Refusal as refusal:
        return _refused_input(refusal)
    wide = segments.days(data, ask.employee_key, ask.start - timedelta(MARGIN), ask.end + timedelta(MARGIN))
    shifts = [s for s in data.shifts if s.employee_key == ask.employee_key]
    clocks = {d.day: segments.clock(d) for d in wide}
    alloc = allocate.allocate(shifts, clocks)
    inside = [d for d in wide if ask.start <= d.day <= ask.end]
    runs = segments.runs(inside)
    away, away_gaps = account.outside(ask.start, ask.end, alloc.pieces, clocks)
    gaps = _in_range(segments.changes(runs, ask.start, ask.end) + alloc.gaps + away_gaps, ask)
    blocked = segments.blocked([g for g in gaps if g["kind"] != "partial_week"])
    folder = sections or trace.sections_dir()
    shells = [_segment([d for d in inside if start <= d.day <= end], alloc, data, ask, ports, folder)
              for one in runs for start, end in segments.cut(one.start, one.end, blocked)]
    return _combine(ask, shells, gaps, alloc, [r.first.jurisdiction for r in runs], away)


def _in_range(gaps: list[dict], ask) -> list[dict]:
    """Each gap clipped to the range; a week it covers outside the range is listed as a partial week."""
    first, last = ask.start.isoformat(), ask.end.isoformat()
    out = []
    for gap in gaps:
        if gap["start"] < first:
            out.append(_outside(gap["start"], min(gap["end"], _day_before(first))))
        if gap["end"] > last:
            out.append(_outside(max(gap["start"], _day_after(last)), gap["end"]))
        clipped = {**gap, "start": max(gap["start"], first), "end": min(gap["end"], last)}
        if clipped["start"] <= clipped["end"]:
            out.append(clipped)
    return out


def _outside(start: str, end: str) -> dict:
    return {"start": start, "end": end, "kind": "partial_week", "reason": OUTSIDE, "rows": []}


def _segment(group: list[segments.Day], alloc, data, ask, ports, folder: Path) -> dict:
    """One segment: `group` is its days, all with the same weekly attributes as the first."""
    day, start, end = group[0], group[0].day, group[-1].day
    place, span = day.jurisdiction, messages.span(start.isoformat(), end.isoformat())
    try:
        _before_hours(day, place, start, end, alloc)
    except Refusal as refusal:
        refusal.context.setdefault("jurisdiction", place)
        return _shell(group, [], [], report.refused(refusal, [], span))
    result = calculate(_record(day, start, end, alloc, ask, data), ports,
                       {d: alloc.lengths[d] for d in _dates(start, end)})
    result["periods"] = [trace.with_chain(p, folder) for p in result["periods"]]
    result["notes"] = [n.replace(notes.HOURS, SHIFT_HOURS) for n in result["notes"]]
    _averaging_row(result, day, span)
    lines, result = _lines_or_refusal(place, start, end, alloc, ports, folder, result)
    clock_notes = [alloc.notes[d] for d in _dates(start, end) if d in alloc.notes]
    return _shell(group, lines, clock_notes, result)


def _averaging_row(result: dict, day: segments.Day, span: str) -> None:
    """A 5.20 refusal of the averaging cell names the attribute row it came from."""
    row = day.rows.get("averaging")
    if result["reason_code"] != "INVALID_INPUT:averaging" or row is None:
        return
    reason = result["detail"].get("reason", "refused by the rule")
    result["detail"] = {**result["detail"], "reason": f"attribute.csv row {row.row_id}, column value: {reason}"}
    result["message"] = messages.message(result["reason_code"], result["detail"], result["jurisdiction"], span)


def _before_hours(day: segments.Day, place, start: date, end: date, alloc) -> None:
    """Exemptions first (no hours are shown for an exempt role), then a parameter a day lacks."""
    if place not in statday.DAYS:
        return  # unresolved or uncovered: period.calculate refuses with the reason
    exemption.check(versions.value(day.rows, "role"), versions.value(day.rows, "exemption_review"), place)
    exemption.excluded({k: versions.value(day.rows, k) for k in ("farm_or_ranch", "collective_agreement")}, place)
    for d in _dates(start, end):
        if d in alloc.refusals:
            raise alloc.refusals[d]


def _record(day: segments.Day, start: date, end: date, alloc, ask, data) -> dict:
    """The DESIGN 5.20 record: hours from the allocation, everything else from Dataset D or the request."""
    value = versions.value
    return {"worker": {"name": None, "person_id": None, "employer_id": None},
            "facts": _facts(day, start, end, data),
            "range": {"from": start.isoformat(), "to": end.isoformat()},
            "work_week_start": value(day.rows, "work_week_start"),
            "daily_hours": {d.isoformat(): report.hours(alloc.hours[d]) for d in _dates(start, end)},
            "weekly_totals": None, "general_holidays": ask.general_holidays,
            "averaging": value(day.rows, "averaging"),
            "banked_time_agreement": value(day.rows, "banked_time_agreement"),
            "role": value(day.rows, "role"), "exemption_review": _review(day),
            "claimed_overtime_hours": None, "policy": ask.policy,
            "modified_work_schedule": value(day.rows, "modified_work_schedule"),
            "farm_or_ranch": value(day.rows, "farm_or_ranch"),
            "collective_agreement": value(day.rows, "collective_agreement")}


def _review(day: segments.Day) -> dict | None:
    """Only instrument, result and the row ID (as `by`): no free text from Dataset D reaches 5.20."""
    row = day.rows.get("exemption_review")
    if row is None:
        return None
    return {"instrument": row.value.get("instrument"), "result": row.value.get("result"),
            "by": f"attribute.csv row {row.row_id}"}


def _facts(day: segments.Day, start: date, end: date, data) -> dict:
    work = versions.employment(day.rows, data, start, end)
    employments = [] if work is None else [{
        "location_jurisdiction": work.location_jurisdiction, "federal_work": work.federal_work,
        "hired_in": work.hired_in, "effective_from": work.effective_from.isoformat(),
        "effective_to": work.effective_to.isoformat()}]
    return {"employments": employments, "residences": [], "presences": []}


def _lines_or_refusal(place, start: date, end: date, alloc, ports, folder: Path, result: dict) -> tuple[list, dict]:
    """The day lines; a definition the corpus cannot quote refuses the segment, unless it already refused."""
    if place not in statday.DAYS:
        return [], result
    try:
        return _day_lines(place, start, end, alloc, ports, folder), result
    except Refusal as refusal:
        if result["status"] == "REFUSED":
            return [], result
        refusal.context.setdefault("jurisdiction", place)
        return [], report.refused(refusal, [], messages.span(start.isoformat(), end.isoformat()))


def _day_lines(place: str, start: date, end: date, alloc, ports, folder: Path) -> list[dict]:
    """One line per statutory day, citing the definition that decides the day."""
    rule = statday.DAYS[place]
    shown = quote(ports, rule.section_id, end, rule.opening)
    proof = trace.chain(rule.section_id, shown["quote"], folder)
    return [{"date": d.isoformat(), "hours": report.hours(alloc.hours[d]), "shift_rows": list(alloc.rows[d]),
             "citation": shown["citation"], "term": rule.term, "quote": shown["quote"], **proof}
            for d in _dates(start, end)]


def _shell(group: list[segments.Day], lines: list, clock_notes: list, result: dict) -> dict:
    """Every attribute row used on any day of the segment, by attribute."""
    used: dict[str, list[str]] = {}
    for day in group:
        for name, row in day.rows.items():
            used.setdefault(name, []).extend([] if row.row_id in used.get(name, []) else [row.row_id])
    return {"start": group[0].day.isoformat(), "end": group[-1].day.isoformat(), "jurisdiction": group[0].jurisdiction,
            "attribute_rows": {name: sorted(ids) for name, ids in sorted(used.items())},
            "days": lines, "notes": clock_notes, "result": result}


def _combine(ask, shells: list[dict], gaps: list[dict], alloc, places: list, away: list[str]) -> dict:
    periods = [p for s in shells for p in s["result"]["periods"]]
    every_gap = _sorted_gaps(gaps + [g for s in shells for g in s["result"]["gaps"]])
    incomplete = bool(every_gap) or any(s["result"]["status"] == "REFUSED" for s in shells)
    compared = claim.compare(ask.claimed_overtime_hours, periods, every_gap)
    if compared:
        compared["on_computed_periods_only"] = incomplete  # a refused segment is not computed either
    lines = [n for s in shells for n in s["notes"]] + away
    lines += [SPLIT_NOTE] if any(s["days"] for s in shells) else []
    out = {"status": None, "reason_code": None, "message": None, "detail": None,
           "employee_key": ask.employee_key, "range": {"from": ask.start.isoformat(), "to": ask.end.isoformat()},
           "segments": shells, "total_overtime_hours": _totals(shells) if periods else None, "gaps": every_gap,
           "claim": compared, "notes": lines + ([GAPS_NOTE] if incomplete and periods else []),
           "hours": account.account(ask.start, ask.end, shells, every_gap, alloc.pieces)}
    out.update(_status(shells, periods, every_gap, ask, next((p for p in places if p), None)))
    out["trace"] = trace.build(ask.employee_key, shells, every_gap)
    return out


def _sorted_gaps(gaps: list[dict]) -> list[dict]:
    """In date order; a week outside the range already listed by a 5.20 partial-week gap is not repeated."""
    kept = [g for g in gaps if not (g["reason"] == OUTSIDE and any(
        o is not g and o["start"] <= g["start"] and g["end"] <= o["end"] for o in gaps))]
    return sorted(kept, key=lambda g: (g["start"], g["end"]))


def _status(shells, periods, gaps, ask, place) -> dict:
    refused = [s["result"] for s in shells if s["result"]["status"] == "REFUSED"]
    if periods:
        return {"status": "PARTIAL" if gaps or refused else "COMPUTED"}
    if refused:
        first = refused[0]
        return {"status": "REFUSED", "reason_code": first["reason_code"], "message": first["message"],
                "detail": first["detail"]}
    shown = messages.message("NO_PERIOD_COMPUTED", {}, place, messages.span(ask.start.isoformat(), ask.end.isoformat()),
                             gaps)
    return {"status": "REFUSED", "reason_code": "NO_PERIOD_COMPUTED", "message": shown, "detail": {}}


def _totals(shells: list[dict]) -> dict:
    periods = [p for s in shells for p in s["result"]["periods"]]
    out = report.totals(periods)
    by_place: dict[str, float] = {}
    for shell in shells:
        for period in shell["result"]["periods"]:
            by_place[shell["jurisdiction"]] = by_place.get(shell["jurisdiction"], 0.0) + period["overtime"]["total"]
    out["by_jurisdiction"] = {k: report.hours(v) for k, v in by_place.items()}
    return out


def _refused_input(refusal: Refusal) -> dict:
    """Dataset D or the request failed its checks: nothing is computed."""
    shown = messages.message(refusal.code, refusal.detail, None, None)
    return {"status": "REFUSED", "reason_code": refusal.code, "message": shown, "detail": refusal.detail,
            "employee_key": None, "range": None, "segments": [], "total_overtime_hours": None, "gaps": [],
            "claim": None, "notes": [], "hours": None, "trace": {"employee_key": None, "segments": [], "gaps": []}}


def _day_before(day: str) -> str:
    return (date.fromisoformat(day) - timedelta(1)).isoformat()


def _day_after(day: str) -> str:
    return (date.fromisoformat(day) + timedelta(1)).isoformat()


def _dates(start: date, end: date) -> list[date]:
    return [start + timedelta(n) for n in range((end - start).days + 1)]
