"""Exemptions before any calculation (DESIGN 5.20 Rule 6). No exemption regulation is loaded, so
a role the 5.7 table excludes refuses NOT_APPLICABLE, and any other role needs the record's own
review of the regulation, reported as the record's assertion."""
from ..service.exemptions import RECORD_ROLES, record_exemption
from ..shifts.messages import missing
from .refusal import Refusal

TOPIC = "overtime_weekly"
REGULATION = {  # the exemption regulation the engine does not have, per jurisdiction
    "CA-ON": "O. Reg. 285/01",
    "CA-BC": "B.C. Reg. 396/95",
    "CA-AB": "Alta. Reg. 14/1997",
    "CA": "regulations under CLC, ss. 167(2)(b) and 175",
}
NOTE = {"CA-ON": "The review also covers any threshold prescribed under ESA 2000, s. 22(1) "
                 "(\"if another threshold is prescribed\").",
        "CA": "The review covers both CLC, s. 167(2)(b) (professions designated by regulation) and the "
              "regulations under s. 175 (which can modify Division I or exempt classes of employees)."}


def check(role: str | None, review: dict | None, jurisdiction: str) -> dict:
    if not role:
        raise missing("role", jurisdiction)
    provision = record_exemption(role, TOPIC, jurisdiction) if role in RECORD_ROLES else None
    if provision is not None:
        shown = {"provision": provision["citation"], "url": provision["url"]}  # no raw role value (5.21)
        raise Refusal("NOT_APPLICABLE", shown, jurisdiction=jurisdiction, exemption=shown)
    regulation = REGULATION[jurisdiction]
    if not _reviewed(review, regulation):
        raise Refusal("NOT_COVERED:exemption_check", {"subject": "exemption check", "regulation": regulation},
                      jurisdiction=jurisdiction)
    line = (f"Exemption check: asserted by the record ({review['by']}), "
            f"not checked by the engine against {regulation}.")
    return {"status": "ASSERTED", "regulation": regulation, "review": review,
            "line": line, "note": NOTE.get(jurisdiction)}


# Exclusions in the loaded Acts (DESIGN 5.20, after verifier pass 3): jurisdiction -> (record field,
# reason code when true, provision, why)
EXCLUSIONS = {
    "CA-AB": ("farm_or_ranch", "NOT_APPLICABLE", "AB ESC, s. 2.1(1)(b)",
              "Division 4, Overtime and Overtime Pay, does not apply to farming or ranching employees"),
    "CA-BC": ("collective_agreement", "NOT_COVERED", "BC ESA, s. 3(2)",
              "a collective agreement's hours and overtime terms can replace Part 4; they are not in the record"),
}


def excluded(flags: dict[str, bool | None], jurisdiction: str) -> None:
    """Refuses when the record does not say whether the Act's exclusion applies, or says it does."""
    if jurisdiction not in EXCLUSIONS:
        return
    field, code, citation, why = EXCLUSIONS[jurisdiction]
    if flags.get(field) is None:
        raise missing(field, jurisdiction)
    if flags[field]:
        raise Refusal(code, {"subject": field.replace("_", " "), "citation": citation, "reason": why},
                      jurisdiction=jurisdiction)


def _reviewed(review: dict | None, regulation: str) -> bool:
    """A review of this jurisdiction's regulation, finding the role not exempt, by someone named."""
    return (review is not None and review.get("instrument") == regulation
            and review.get("result") == "not_exempt" and bool(review.get("by")))
