"""The period calculation's output and its text form (DESIGN 5.20, Output)."""
from collections.abc import Iterable

from ..service.validator import validate_numbers
from ..shifts.messages import message
from .compute import Overtime
from .refusal import Refusal
from .rules import rate_key
from .sections import CITATION
from .weeks import Period

PLACES = 6  # decimal places kept in hours figures, so 0.1 + 0.2 prints as 0.3
NO_RATE_WORDS = "no rate: an overtime agreement (AB ESC, s. 22(2))"
GAP_WORDS = {"partial_week": "partial week", "partial_period": "partial averaging period", "missing_days": "missing days", "holiday": "holiday"}


def ground(statements: Iterable[tuple[str, str, str]]) -> None:
    """(statement, citation label, cited text): every number a statement states as law must be in
    its cited text (validate_numbers, the rule /answer uses); otherwise refuse UNGROUNDED_NUMBER."""
    for statement, label, cited in statements:
        problems = validate_numbers(statement, [label], [cited])
        if problems:
            raise Refusal("UNGROUNDED_NUMBER", {"citation": label, "statement": statement,
                                                "numbers": [p[1].split(":", 1)[1] for p in problems]})


def hours(value: float) -> float:
    return round(value, PLACES) + 0.0


def by_rate(rates: dict[str, float], wording: dict[str, str]) -> dict:
    """Hours per rate, keyed by the rate's value as read; `rates` gives each rate in the text's words."""
    return {"by_rate": {k: hours(v) for k, v in rates.items()}, "total": hours(sum(rates.values())),
            "rates": {k: wording.get(k, NO_RATE_WORDS) for k in rates}}


def period(span: Period, kind: str, worked: float, overtime: Overtime, extra: Iterable[str]) -> dict:
    section_ids = list(dict.fromkeys([r.section_id for r in overtime.rules] + list(extra)))
    return {"start": span.start.isoformat(), "end": span.end.isoformat(), "kind": kind,
            "hours_worked": hours(worked), "overtime": by_rate(overtime.by_rate, _wording(overtime)),
            "figures": _figures(overtime.figures), "section_ids": section_ids,
            "citations": [CITATION[s] for s in section_ids],
            "law": [{"citation": r.citation, "quote": r.span} for r in overtime.rules]}


def totals(periods: list[dict]) -> dict:
    rates: dict[str, float] = {}
    wording: dict[str, str] = {}
    for p in periods:
        wording.update(p["overtime"]["rates"])
        for key, value in p["overtime"]["by_rate"].items():
            rates[key] = rates.get(key, 0.0) + value
    return by_rate(rates, wording)


def refused(refusal: Refusal, trace: list[dict], dates: str | None = None) -> dict:
    """The refusal with its exact `message` (DESIGN 5.21 item 3); `dates` is `<from>..<to>`."""
    out = _empty(trace)
    out.update({"status": "REFUSED", "reason_code": refusal.code, "detail": refusal.detail})
    out.update(refusal.context)
    out["message"] = message(refusal.code, refusal.detail, out["jurisdiction"], dates, out["gaps"])
    return out


def computed(fields: dict, trace: list[dict]) -> dict:
    out = _empty(trace)
    out.update(fields)
    out["status"] = "PARTIAL" if out["gaps"] else "COMPUTED"
    return out


def render_text(result: dict, name: str = "", span: str = "") -> str:
    parts = [name, result["jurisdiction"] or "jurisdiction not resolved", span]
    lines = [f"Overtime over a period: {', '.join(p for p in parts if p)}: {result['status']}"]
    if result["status"] == "REFUSED":
        lines.append(f"Refused: {result['message']}")
        lines += [f"  {k}: {v}" for k, v in result["detail"].items()]
    if result["exemption"]:
        lines.append(result["exemption"].get("line") or f"Exemption: {result['exemption'].get('provision')}")
    lines += [f"Flag: {f['code']} ({f['citation']}: \"{f['quote']}\")" for f in result["flags"]]
    lines += [_period_line(p) for p in result["periods"]]
    if result["total_overtime_hours"]:
        lines.append(_total_line(result["total_overtime_hours"]))
    lines += [f"Gap: {g['start']} to {g['end']}, {GAP_WORDS[g['kind']]}: {g['reason']}" for g in result["gaps"]]
    lines += _claim_lines(result["claim"]) + _policy_lines(result["policy"]) + _banked_lines(result["banked"])
    lines += [f"Note: {n}" for n in result["notes"]]
    return "\n".join(lines) + "\n"


def _empty(trace: list[dict]) -> dict:
    return {"status": None, "reason_code": None, "message": None, "detail": None, "jurisdiction": None,
            "periods": [],
            "total_overtime_hours": None, "gaps": [], "claim": None, "policy": None, "banked": None,
            "exemption": None, "flags": [], "notes": [], "quotes": {}, "trace": trace}


def _wording(overtime: Overtime) -> dict[str, str]:
    """Each rate key with the words its rule was read from, e.g. "1.5": "one and one-half times"."""
    found: dict[str, str] = {}
    for rule in overtime.rules:
        if rule.name.endswith("rate"):
            found.setdefault(rate_key(rule), rule.span)
    return found


def _figures(figures: dict) -> dict:
    return {k: (_figures(v) if isinstance(v, dict) else hours(v) if isinstance(v, float) else v)
            for k, v in figures.items()}


def _shown(value: float) -> str:
    return f"{value:g}"


def _rates(part: dict) -> str:
    return ", ".join(f"{_shown(v)} at \"{part['rates'][k]}\"" for k, v in part["by_rate"].items())


def _period_line(p: dict) -> str:
    law = "; ".join(f"{q['citation']}: \"{q['quote']}\"" for q in p["law"])
    return (f"{p['start']} to {p['end']} ({p['kind'].replace('_', ' ')}): {_shown(p['hours_worked'])} hours worked, "
            f"overtime {_shown(p['overtime']['total'])} ({_rates(p['overtime'])}). {law}")


def _total_line(total: dict) -> str:
    return f"Total overtime required: {_shown(total['total'])} hours ({_rates(total)})"


def _claim_lines(claim: dict | None) -> list[str]:
    if claim is None:
        return []
    scope = " (on the computed periods only)" if claim["on_computed_periods_only"] else ""
    drivers = ", ".join(f"{d['start']} to {d['end']} ({_shown(d['overtime'])})" for d in claim["drivers"])
    return [(f"Claimed: {_shown(claim['claimed'])} hours. Required on the records supplied: "
            f"{_shown(claim['required'])} hours. Difference: {claim['difference']:+g} hours{scope}."),
            f"Periods driving it, largest first: {drivers or 'none'}.", claim["fact_line"]]


def _policy_lines(policy: dict | None) -> list[str]:
    if policy is None:
        return []
    lines = [f"Policy: pays {_shown(policy['pays_overtime_hours'])} overtime hours, below the "
             f"{_shown(policy['required'])} required: {flag}. The statutory figure stands." for flag in policy["flags"]]
    lines += [f"  {q['citation']}: \"{q['quote']}\"" for q in policy["no_waiver"]]
    approval = policy["approval"]
    if approval and approval["status"] == "NOT_COVERED":
        lines.append(f"Pre-approval: not covered; the rule is in {approval['regulation']}, which is not loaded.")
    elif approval:
        lines.append(f"Pre-approval: {approval['answer']} {approval['citation']}: \"{approval['quote']}\"")
    if approval:
        lines.append(approval["fact_line"])
    return lines


def _banked_lines(banked: dict | None) -> list[str]:
    if banked is None:
        return []
    cited = ", ".join(c["citation"] for c in banked["conditions"])
    if banked["time_off_hours"] is not None:
        return [(f"Time off in lieu: {_shown(hours(banked['time_off_hours']))} hours "
                f"({banked['ratio']['citation']}: \"{banked['ratio']['quote']}\"); conditions: {cited}.")]
    return [f"Time off in lieu: {banked['note']} Conditions: {cited}."]
