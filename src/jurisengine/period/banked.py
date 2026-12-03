"""Time off in lieu or banked time (DESIGN 5.20 Rule 7). The conditions are always quoted; hours
are converted only with an agreement and only where the text states an hours ratio."""
from datetime import date

from .rules import TIME_OFF, Rule, read
from .sections import quote

CONDITIONS = {
    "CA-ON": ("on-esa-2000:s22(7)", "on-esa-2000:s1(3)"),
    "CA-BC": ("bc-esa-1996:s42(1)", "bc-esa-1996:s42(2)"),
    "CA": ("ca-clc-1985:s174(1)(b)", "ca-clc-1985:s174(2)", "ca-clc-1985:s174(3)"),
    "CA-AB": ("ab-esc-2000:s23(1)", "ab-esc-2000:s23(2)"),
}
NO_RATIO = {
    "CA-BC": "BC ESA credits overtime wages to a time bank, not hours of time off: no conversion to hours.",
    "CA-AB": "AB ESC states no ratio of time off to overtime hours: no conversion to hours.",
}
NO_AGREEMENT = "The record states no agreement: the conditions only, no conversion."
# Alberta: an overtime agreement displaces the s. 22(1) rate (s. 22(2)); the agreement's deemed terms
OVERTIME_AGREEMENT = {"CA-AB": ("ab-esc-2000:s22(2)", "ab-esc-2000:s23(2)(a)", "ab-esc-2000:s23(2)(b)")}


def report(agreed: bool, jurisdiction: str, overtime: float, ports, as_of: date) -> tuple[dict, Rule | None]:
    """The banked-time part of the output, and the ratio rule when one was read (for grounding)."""
    conditions = [quote(ports, s, as_of) for s in CONDITIONS[jurisdiction]]
    if jurisdiction not in TIME_OFF:
        part = {"conditions": conditions, "agreement": agreed, "time_off_hours": None, "note": NO_RATIO[jurisdiction]}
        if agreed and jurisdiction in OVERTIME_AGREEMENT:
            part["overtime_agreement"] = [quote(ports, s, as_of) for s in OVERTIME_AGREEMENT[jurisdiction]]
        return part, None
    if not agreed:
        return {"conditions": conditions, "agreement": agreed, "time_off_hours": None, "note": NO_AGREEMENT}, None
    ratio = read(ports, "time_off_ratio", TIME_OFF[jurisdiction], as_of)
    return {"conditions": conditions, "agreement": agreed, "time_off_hours": ratio.value * overtime,
            "ratio": {"citation": ratio.citation, "quote": ratio.span}, "note": None}, ratio
