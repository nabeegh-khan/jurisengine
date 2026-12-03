"""The output's fixed notes and the sections they quote (DESIGN 5.20, notes; after verifier pass 2).

Each note that names a provision quotes it, read through the ports at run time."""
from datetime import date

from .sections import CITATION, quote

HOURS = ("Hours are arithmetic on the record's hours, taken per calendar date as the statute's day; "
         "a shift over midnight is attributed by the record, not by the engine. No wage amounts: hours only.")
# Provisions that decide whether time counts as work, all outside the calculation:
# (section ID, definition opening words or None, what it decides)
WORK = {
    "CA-BC": (("bc-esa-1996:s1(2)", None, "on call at a location the employer designates"),
              ("bc-esa-1996:s32(2)", None, "a meal break when the employee must work or be available"),
              ("bc-esa-1996:s1(1)", '"day" means', "the day, for a shift over midnight")),
    "CA": (("ca-clc-1985:s169.1(1)", None, "a break at the employer's disposal"),
           ("ca-clc-1985:s166", "day means", "the day")),
    "CA-AB": (("ab-esc-2000:s1(1)", "“work day” means", ("the work day, which can follow the employer's "
               "consistent practice")),),
}
CANADA = ("Canada: CLC, s. 166 defines standard hours of work as \"{span}\"; the record states that no s. 170 "
          "modified work schedule applies, so s. 169(1)(a) gives them. The week's standard hours are read as the "
          "smaller of the weekly standard and the sum of each day's hours up to the daily standard, and overtime "
          "as the rest: a reading of CLC, s. 166 and s. 169(1)(a), not a method the Act states.")
BC_S36 = ("BC ESA, s. 36(1) is outside this calculation: daily totals cannot show the consecutive hours free from "
          "work, so its premium is not computed. \"{span}\"")
AVERAGING = ("Averaging agreement: assumed valid from the record; its conditions are quoted "
             "(ESA 2000, s. 22(2)(a), s. 22(3) and s. 1(3), an agreement in writing).")
ALBERTA = ("Alberta: AB ESC, s. 1(1)(n)(ii) counts as hours of work \"{span}\"; the record's daily hours must "
           "include such banked time taken.")
GAPS = "The required figure covers the computed periods only; the gaps are not computed."
BC_HOLIDAY = ("BC ESA, s. 46 holiday pay is outside this calculation: a week with hours worked on a listed holiday "
              "is listed as a gap, not computed.")


def build(place: str, averaged: bool, holes: list[dict], extra: str | None, ports, as_of: date) -> tuple[list, dict]:
    """(notes, {citation: [verbatim spans]}) for the jurisdiction and the result's gaps."""
    spans: dict[str, list[str]] = {}
    notes = [_hours(place, ports, as_of, spans)]
    if place == "CA":
        notes.append(CANADA.format(span=_quote(ports, "ca-clc-1985:s166", "standard hours of work means", as_of,
                                               spans)))
    if place == "CA-AB":
        notes.append(ALBERTA.format(span=_quote(ports, "ab-esc-2000:s1(1)", "(ii) time off with pay instead of "
                                                "overtime pay provided", as_of, spans)))
    if place == "CA-BC":
        notes.append(BC_S36.format(span=_quote(ports, "bc-esa-1996:s36(1)", None, as_of, spans)))
    if averaged:
        notes.append(AVERAGING)
    if holes:
        notes.append(GAPS)
    if place == "CA-BC" and any(h["kind"] == "holiday" for h in holes):
        notes.append(BC_HOLIDAY)
    if extra:
        notes.append(extra)
    return notes, spans


def _hours(place: str, ports, as_of: date, spans: dict) -> str:
    named = []
    for section_id, term, decides in WORK.get(place, ()):
        _quote(ports, section_id, term, as_of, spans)
        named.append(f"{CITATION[section_id]} ({decides})")
    if not named:
        return HOURS
    return f"{HOURS} Whether time counts as work is decided outside the calculation: {'; '.join(named)}."


def _quote(ports, section_id: str, term: str | None, as_of: date, spans: dict) -> str:
    shown = quote(ports, section_id, as_of, term)
    lines = spans.setdefault(shown["citation"], [])
    if shown["quote"] not in lines:
        lines.append(shown["quote"])
    return shown["quote"]
