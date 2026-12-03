"""The order of DESIGN 5.20: parse, resolve, exemptions, inputs the rule needs, averaging, the
consolidation window, the rules read from the text, then each period, the claim, the policy and
banked time. Any step can refuse; the first refusal is the result."""
from datetime import timedelta

from ..shifts import messages
from . import (
    averaging,
    banked,
    claim,
    compute,
    exemption,
    gaps,
    inputs,
    jurisdiction,
    notes,
    policy,
    report,
    weeks,
)
from .refusal import Refusal
from .rules import READERS, read_all
from .sections import CITATION, quote, text

EXTRA_SECTIONS = {"CA-AB": ("ab-esc-2000:s21",), "CA": ("ca-clc-1985:s166",)}  # cited on each period line
DEFINITIONS = {"CA": (("ca-clc-1985:s166", "overtime means"),)}  # quoted besides the week's definition


def calculate(raw: dict, ports, day_lengths: dict | None = None) -> dict:
    trace: list[dict] = []
    try:
        record = inputs.parse(raw, day_lengths)
    except Refusal as refusal:
        return report.refused(refusal, trace)
    try:
        return _calculate(record, ports, trace)
    except Refusal as refusal:
        return report.refused(refusal, trace, messages.span(record.range_from.isoformat(), record.range_to.isoformat()))


def _calculate(record: inputs.Record, ports, trace: list[dict]) -> dict:
    place = jurisdiction.resolve_record(record, ports, set(READERS))
    trace.append({"step": "resolve", "jurisdiction": place})
    try:
        return _for_jurisdiction(place, record, ports, trace)
    except Refusal as refusal:
        refusal.context.setdefault("jurisdiction", place)
        raise


def _for_jurisdiction(place: str, record: inputs.Record, ports, trace: list[dict]) -> dict:
    found = exemption.check(record.role, record.exemption_review, place)
    exemption.excluded({"farm_or_ranch": record.farm_or_ranch,
                        "collective_agreement": record.collective_agreement}, place)
    inputs.require_for(record, place)
    start = weeks.week_start(record, place)
    if record.averaging:
        averaging.gate(place)
    jurisdiction.check_window(record, ports, place)
    as_of = record.range_to  # the statute text is read as of the range's last day
    _no_modified_schedule(record, place, ports, as_of)
    limits = averaging.limits(record, ports, as_of) if record.averaging else ()
    rules = read_all(ports, place, as_of)
    if place == "CA-AB" and record.banked_time_agreement:
        rules.pop("rate")  # s. 22(2): the s. 22(1) rate does not apply under an overtime agreement
    trace.append({"step": "rules", "read": {name: [r.section_id, r.value] for name, r in rules.items()}})
    weeks.check_weekly_totals(record, start.weekday)
    periods, holes = _periods(record, place, start, rules, limits)
    if not periods:
        raise Refusal("NO_PERIOD_COMPUTED", {"reason": "no period could be computed; see the gaps"}, gaps=holes)
    total = report.totals(periods)
    banked_part, ratio = banked.report(record.banked_time_agreement, place, total["total"], ports, as_of)
    used = [*rules.values(), *limits, *([ratio] if ratio else [])]
    report.ground((r.span, r.citation, r.source) for r in used)
    lines, spans = notes.build(place, bool(record.averaging), holes, found.get("note"), ports, as_of)
    fields = {"jurisdiction": place, "periods": periods, "total_overtime_hours": total, "gaps": holes,
              "claim": claim.compare(record.claimed_overtime_hours, periods, holes),
              "policy": policy.assess(record.policy, place, total["total"], ports, as_of),
              "banked": banked_part, "exemption": found, "flags": _flags(start, ports, as_of),
              "notes": lines, "quotes": _quotes(ports, as_of, used, start, record, place, holes, spans)}
    return report.computed(fields, trace)


def _periods(record, place, start, rules, limits) -> tuple[list[dict], list[dict]]:
    if record.averaging:
        spans = weeks.averaging_periods(record, start.weekday)
    else:
        spans = [(p, "week") for p in weeks.weeks(record, start.weekday)]
    extra = (start.section_id, *EXTRA_SECTIONS.get(place, ()))
    periods, holes = [], []
    for span, kind in spans:
        week_starts = [span.start + timedelta(weeks.WEEK * i) for i in range(len(span.dates()) // weeks.WEEK)]
        hole = gaps.gap(span, record, place, week_starts, kind.replace("_", " "))
        if hole:
            holes.append(hole)
            continue
        worked = gaps.hours(span, record, week_starts)
        overtime = _overtime(place, kind, worked, len(week_starts), rules, limits)
        periods.append(report.period(span, kind, sum(worked), overtime, extra))
    return periods, holes


def _overtime(place, kind, worked, n_weeks, rules, limits) -> compute.Overtime:
    if place != "CA-ON":
        return compute.DAILY[place](worked, rules)
    if kind == "averaging_period":
        return compute.ontario_averaged(sum(worked), n_weeks, rules, limits)
    return compute.ontario(sum(worked), rules)


def _flags(start: weeks.WeekStart, ports, as_of) -> list[dict]:
    if start.flag is None:
        return []
    shown = quote(ports, start.section_id, as_of, start.term)
    return [{"code": start.flag, "citation": shown["citation"], "quote": shown["quote"],
             "detail": f"the statute's week starts on {start.weekday.capitalize()}; the record's value is not used"}]


def _no_modified_schedule(record, place, ports, as_of) -> None:
    """CLC s. 166: standard hours may come from a s. 170 schedule, which the record does not hold."""
    if place == "CA" and record.modified_work_schedule:
        shown = quote(ports, "ca-clc-1985:s170(2)", as_of)
        raise messages.missing("schedule", place, quote=shown["quote"],
                      reason="a s. 170 modified work schedule sets other standard hours")


def _quotes(ports, as_of, used, start, record, place, holes, spans) -> dict[str, str]:
    """Each cited section's text, verbatim: whole subsections, or for a definitions section the
    definitions relied on (with those the notes quote), each a verbatim span on its own line."""
    quotes = {r.citation: r.source for r in used}
    spans = {citation: list(lines) for citation, lines in spans.items()}
    for section_id, term in ((start.section_id, start.term), *DEFINITIONS.get(place, ())):
        shown = quote(ports, section_id, as_of, term)
        lines = spans.setdefault(shown["citation"], [])
        if shown["quote"] not in lines:
            lines.append(shown["quote"])
    quotes.update({citation: "\n".join(lines) for citation, lines in spans.items()})
    for section_id in EXTRA_SECTIONS.get(place, ()):
        quotes.setdefault(CITATION[section_id], text(ports, section_id, as_of))
    for hole in holes:
        if "section_id" in hole:
            quotes.setdefault(hole["citation"], text(ports, hole["section_id"], as_of))
    if record.averaging and place == "CA-ON":
        for section_id in averaging.CONDITIONS:
            quotes.setdefault(CITATION[section_id], text(ports, section_id, as_of))
    return quotes
