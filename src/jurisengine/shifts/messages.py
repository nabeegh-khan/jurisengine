"""The exact refusal texts (DESIGN 5.21, item 3): one template per reason code, for the period
calculation (5.20) and the shift engine (5.21) alike. Every refusal's `message` is built here.

A missing parameter names the provision that makes it necessary: the corpus short cite, a term
the cited text uses, and why it is needed (to split the range, to compute a rule, to check
exemptions). Terms are the cited sections' own words (a test reads each one in the corpus).

The package's __init__ imports nothing, so period/ can import this module without a cycle."""
SPLIT, COMPUTE, EXEMPT = "split", "compute", "check exemptions"

# parameter -> (purpose, {jurisdiction: (section ID, or a regulation the corpus does not hold; term)})
PARAMETERS = {
    "work_week_start": (SPLIT, {"CA-ON": ("on-esa-2000:s1(1)", "work week"),
                                "CA-AB": ("ab-esc-2000:s1(1)", "work week")}),
    "work_week_start_time": (SPLIT, {"CA-ON": ("on-esa-2000:s1(1)", "work week")}),
    "day_start_time": (SPLIT, {"CA": ("ca-clc-1985:s166", "day"), "CA-AB": ("ab-esc-2000:s1(1)", "work day")}),
    "daily_hours": (COMPUTE, {"CA-ON": ("on-esa-2000:s22(1)", "work week"), "CA-BC": ("bc-esa-1996:s40(1)", "a day"),
                              "CA": ("ca-clc-1985:s169(1)(a)", "in a day"), "CA-AB": ("ab-esc-2000:s21(a)", "work day")}),
    "general_holidays": (COMPUTE, {"CA-ON": ("on-esa-2000:s31", "public holiday"),
                                   "CA-BC": ("bc-esa-1996:s46", "statutory holiday"),
                                   "CA": ("ca-clc-1985:s169(3)", "general holiday"),
                                   "CA-AB": ("ab-esc-2000:s33", "general holiday")}),
    "modified_work_schedule": (COMPUTE, {"CA": ("ca-clc-1985:s170", "work schedule")}),
    "schedule": (COMPUTE, {"CA": ("ca-clc-1985:s170", "work schedule")}),
    "scheduled_hours": (COMPUTE, {"CA-BC": ("bc-esa-1996:s37(6)", "hours scheduled")}),
    "farm_or_ranch": (EXEMPT, {"CA-AB": ("ab-esc-2000:s2.1(1)(b)", "Overtime and Overtime Pay")}),
    "collective_agreement": (EXEMPT, {"CA-BC": ("bc-esa-1996:s3(2)", "collective agreement")}),
    # the exemption regulations are not in the corpus (DESIGN 5.20 Rule 6): named, not quoted
    "role": (EXEMPT, {"CA-ON": ("O. Reg. 285/01", "exemption"), "CA-BC": ("B.C. Reg. 396/95", "exemption"),
                      "CA-AB": ("Alta. Reg. 14/1997", "exemption"),
                      "CA": ("regulations under CLC, ss. 167(2)(b) and 175", "exemption")}),
}

TEMPLATES = {
    "MISSING_PARAMETER": "MISSING_PARAMETER: {parameter} for {jurisdiction} ({citation} '{term}'); "
                         "needed to {purpose} {span}",
    "INVALID_INPUT": "INVALID_INPUT: {parameter}: {reason}",
    "NOT_APPLICABLE": "NOT_APPLICABLE: the overtime rules do not apply for {jurisdiction} ({citation}); "
                      "{reason}; {span}",
    "NOT_COVERED": "NOT_COVERED: {subject} for {jurisdiction} ({citation}); {reason}; {span}",
    "NO_PERIOD_COMPUTED": "NO_PERIOD_COMPUTED: no whole period to compute for {jurisdiction}; gaps: {gaps}; {span}",
    "AVERAGING_PERIOD_OVER_LIMIT": "AVERAGING_PERIOD_OVER_LIMIT: {weeks} weeks for {jurisdiction} "
                                   "({citation} '{quote}'); {span}",
    "OUTSIDE_CONSOLIDATION": "OUTSIDE_CONSOLIDATION: {date} for {jurisdiction} is outside the text loaded "
                             "({windows}); {span}",
    "JURISDICTION_UNRESOLVED": "JURISDICTION_UNRESOLVED: no single jurisdiction; clarify {clarify}; {span}",
    "RULE_NOT_READ": "RULE_NOT_READ: {parameter} for {jurisdiction}; {what} was not found; {span}",
    "UNGROUNDED_NUMBER": "UNGROUNDED_NUMBER: {numbers} not in {citation} for {jurisdiction}; {span}",
}
NO_REVIEW = "the regulation is not loaded and the record carries no review of it"
UNRESOLVED = "an unresolved jurisdiction"
UNSTATED = "not stated"  # a detail the refusal did not carry: the message is still built


def missing(parameter: str, jurisdiction: str, **detail):
    """MISSING_PARAMETER:<parameter>, naming the provision that needs it in this jurisdiction. The
    period package imports this module, so its own modules are imported here, at the call."""
    from ..period.refusal import Refusal
    from ..period.sections import CITATION
    purpose, cited = PARAMETERS[parameter]
    source, term = cited[jurisdiction]
    shown = {"parameter": parameter, "citation": CITATION.get(source, source), "term": term, "purpose": purpose}
    return Refusal(f"MISSING_PARAMETER:{parameter}", {**shown, **detail}, jurisdiction=jurisdiction)


def span(start: str, end: str) -> str:
    return f"{start}..{end}"


def message(code: str, detail: dict | None, jurisdiction: str | None, dates: str | None,
            gaps: list[dict] | None = None) -> str:
    """The refusal's exact text. `dates` is the segment or record range, `<from>..<to>`; a detail
    `span` (a shift's local start and end) takes its place."""
    base, _, parameter = code.partition(":")
    detail = detail or {}
    fields = {"parameter": parameter, "jurisdiction": jurisdiction or UNRESOLVED,
              "span": detail.get("span") or dates or "the record", **_FIELDS[base](detail, gaps or [])}
    return TEMPLATES[base].format(**fields)


def _missing(detail: dict, _gaps) -> dict:
    return {k: detail.get(k, UNSTATED) for k in ("citation", "term", "purpose")}


def _invalid(detail: dict, _gaps) -> dict:
    problems = detail.get("problems")
    reason = "; ".join(p["reason"] for p in problems) if problems else detail.get("reason", UNSTATED)
    return {"reason": reason}


def _not_applicable(detail: dict, _gaps) -> dict:
    citation = detail.get("provision") or detail.get("citation")
    reason = "the record's role is excluded" if detail.get("provision") else detail.get("reason", UNSTATED)
    return {"citation": citation, "reason": reason}


def _not_covered(detail: dict, _gaps) -> dict:
    citation = detail.get("regulation") or detail.get("citation") or "no rules loaded"
    reason = NO_REVIEW if "regulation" in detail else detail.get("reason", "")
    return {"subject": detail.get("subject", UNSTATED), "citation": citation, "reason": reason}


def _no_period(_detail: dict, gaps: list[dict]) -> dict:
    words = {"partial_week": "partial week", "partial_period": "partial averaging period"}
    shown = [f"{g['start']}..{g['end']} ({words.get(g['kind'], g['kind'].replace('_', ' '))})" for g in gaps]
    return {"gaps": ", ".join(shown) or "none"}


def _averaging(detail: dict, _gaps) -> dict:
    return {k: detail.get(k, UNSTATED) for k in ("weeks", "citation", "quote")}


def _outside(detail: dict, _gaps) -> dict:
    return {"date": detail.get("date", UNSTATED), "windows": ", ".join(detail.get("windows") or ()) or "none"}


def _unresolved(detail: dict, _gaps) -> dict:
    return {"clarify": ", ".join(detail.get("clarify") or ()) or "nothing the data can settle"}


def _not_read(detail: dict, _gaps) -> dict:
    if "wording" in detail:
        return {"what": f"the wording '{detail['wording']}'"}
    if "term" in detail:
        return {"what": f"the term '{detail['term']}'"}
    return {"what": f"the section's text as of {detail.get('as_of', 'the date')}"}


def _ungrounded(detail: dict, _gaps) -> dict:
    return {"numbers": ", ".join(detail.get("numbers") or ()) or UNSTATED, "citation": detail.get("citation", UNSTATED)}


_FIELDS = {"MISSING_PARAMETER": _missing, "INVALID_INPUT": _invalid, "NOT_APPLICABLE": _not_applicable,
           "NOT_COVERED": _not_covered, "NO_PERIOD_COMPUTED": _no_period,
           "AVERAGING_PERIOD_OVER_LIMIT": _averaging, "OUTSIDE_CONSOLIDATION": _outside,
           "JURISDICTION_UNRESOLVED": _unresolved, "RULE_NOT_READ": _not_read, "UNGROUNDED_NUMBER": _ungrounded}
