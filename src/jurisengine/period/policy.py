"""Employer policy against statute (DESIGN 5.20 Rule 5). The statutory figure is never changed by
a policy; a policy that pays less is flagged with the no-waiver provision, and a pre-approval rule
is answered from the text where the text answers it."""
from datetime import date

from .inputs import Policy
from .sections import quote

NO_WAIVER = {
    "CA-ON": ("on-esa-2000:s5(1)", "on-esa-2000:s5(2)"),
    "CA-BC": ("bc-esa-1996:s4",),
    "CA": ("ca-clc-1985:s168(1)",),
    "CA-AB": ("ab-esc-2000:s4", "ab-esc-2000:s3"),
}
APPROVAL = {  # jurisdiction -> (answer, [(section ID, definition opening words or None)])
    "CA-BC": (("Overtime wages are owed when the employer requires, or directly or indirectly allows, the work; "
              "pre-approval is not a condition in the text."),
              [("bc-esa-1996:s35(1)", None), ("bc-esa-1996:s1(1)", '"work" means')]),
    "CA": (("Overtime pay is due when the employee is required or permitted to work overtime; "
           "pre-approval is not a condition in the text."),
           [("ca-clc-1985:s174(1)", None)]),
    "CA-AB": (("Hours of work are the time during which the employee works for the employer; "
              "the definition sets no approval condition."),
              [("ab-esc-2000:s1(1)", "“hours of work” means")]),
}
NOT_LOADED = {"CA-ON": "O. Reg. 285/01"}  # where the deemed-work rule sits, not loaded
FACT_LINE = "Whether the employer required, permitted or allowed the work is a question of fact."


def assess(policy: Policy | None, jurisdiction: str, required: float, ports, as_of: date) -> dict | None:
    if policy is None:
        return None
    below = policy.pays_overtime_hours is not None and policy.pays_overtime_hours < required
    return {"pays_overtime_hours": policy.pays_overtime_hours, "required": required,
            "flags": ["POLICY_BELOW_STATUTE"] if below else [],
            "no_waiver": [quote(ports, s, as_of) for s in NO_WAIVER[jurisdiction]] if below else [],
            "approval": _approval(jurisdiction, ports, as_of) if policy.pre_approval_required else None}


def _approval(jurisdiction: str, ports, as_of: date) -> dict:
    if jurisdiction in NOT_LOADED:
        return {"status": "NOT_COVERED", "regulation": NOT_LOADED[jurisdiction],
                "reason": "the Act does not define work; the deemed-work rule is in a regulation not loaded",
                "fact_line": FACT_LINE}
    answer, cited = APPROVAL[jurisdiction]
    quotes = [quote(ports, section_id, as_of, term) for section_id, term in cited]
    return {"status": "ANSWERED", "answer": answer, "citation": quotes[0]["citation"],
            "quote": quotes[0]["quote"], "also": quotes[1:], "fact_line": FACT_LINE}
