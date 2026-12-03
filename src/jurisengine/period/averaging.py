"""Averaging agreements (DESIGN 5.20 Rule 3): computed in Ontario within s. 22(2)'s limits;
refused elsewhere, naming the provision that decides."""
from datetime import date

from ..shifts.messages import missing
from .inputs import Record
from .refusal import Refusal
from .rules import AVERAGING, Rule, read
from .sections import CITATION

REFUSED = {  # jurisdiction -> (reason code, provision, why)
    "CA-BC": ("MISSING_PARAMETER:scheduled_hours", "bc-esa-1996:s37(6)",
              "overtime under an averaging agreement depends on the hours scheduled for each day"),
    "CA": ("NOT_COVERED", "ca-clc-1985:s169(2)", "the averaging method is prescribed by regulations not loaded"),
    "CA-AB": ("NOT_COVERED", "ab-esc-2000:s1(1)", ("overtime hours under an averaging arrangement are determined "
              "in accordance with the regulations, which are not loaded")),
}
ALSO_CITED = {"CA-AB": ("ab-esc-2000:s23.1(1)",)}
# Ontario: the conditions of a valid agreement, quoted with the assumption (s. 22(2)(a), (3), s. 1(3))
CONDITIONS = ("on-esa-2000:s22(2)", "on-esa-2000:s22(3)", "on-esa-2000:s22(3.1)", "on-esa-2000:s22(3.2)",
              "on-esa-2000:s1(3)")


def gate(jurisdiction: str) -> None:
    """Refuse averaging where it is not computed, before any text is read."""
    if jurisdiction in REFUSED:
        code, section_id, why = REFUSED[jurisdiction]
        cited = [CITATION[s] for s in (section_id, *ALSO_CITED.get(jurisdiction, ()))]
        if code.startswith("MISSING_PARAMETER:"):
            raise missing(code.partition(":")[2], jurisdiction, provisions=cited, reason=why)
        raise Refusal(code, {"subject": "averaging", "citation": CITATION[section_id], "provisions": cited,
                             "reason": why}, jurisdiction=jurisdiction)


def limits(record: Record, ports, as_of: date) -> tuple[Rule, Rule]:
    """Ontario s. 22(2): the period's least and greatest weeks, read from the text; a period
    outside them refuses."""
    least = read(ports, "least_weeks", AVERAGING["least_weeks"], as_of)
    most = read(ports, "most_weeks", AVERAGING["most_weeks"], as_of)
    weeks = record.averaging.weeks
    if weeks > most.value:
        raise Refusal("AVERAGING_PERIOD_OVER_LIMIT", {"citation": most.citation, "quote": most.span, "weeks": weeks})
    if weeks < least.value:
        raise Refusal("INVALID_INPUT:averaging", {"citation": least.citation, "quote": least.span, "weeks": weeks,
                                                  "reason": f"fewer weeks than {least.citation} allows"})
    return least, most
