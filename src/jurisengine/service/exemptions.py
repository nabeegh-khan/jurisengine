"""Exemptions the question itself states (DESIGN 5.7, BUILD.md 17:35 beat 2).

A question that says the asker is a manager or supervisor, in an overtime cell whose statute
or regulation excludes such workers, is refused NOT_APPLICABLE, naming the provision. The
provisions were read from the official texts on 12 Nov 2026 (DECISIONS.md)."""
import re

from .retrieval import without_format_characters

# Role words per provision: "superintendent" is the Canada Labour Code's word only; a BC supervisor
# fits the regulation's "manager" definition (s. 1: principal responsibilities of supervising or directing).
ONTARIO_ROLES = ("manager", "managerial", "supervisor", "supervisory")
BC_ROLES = ("manager", "managerial", "supervisor", "supervisory")
CLC_ROLES = ("manager", "managerial", "superintendent")

# Conservative by design (three verifier passes and two delta checks each found phrasings that a
# looser pattern refused for a non-manager): every doubt falls on the safe side, an answer with the
# regulation caveat. A refusal needs the whole question to be exactly two sentences:
# 1. a plain statement of the asker's own role and nothing else, ending in a full stop: "I am" /
#    "I'm" / "Im" / "I work as", optionally "currently" or "now", then "a" or "an", at most one
#    listed qualifier, the role word, and optionally "in" plus a province or territory;
# 2. one question from a closed allow-list about the asker's own overtime: "Am I owed / Do I get /
#    Am I entitled to / Am I eligible for [paid] [daily|weekly] overtime [pay] [after [working] N hours
#    [a day|a week|in a day|in a week]]?" (a blocklist on an open sentence leaked, delta check 3).
QUALIFIERS = ("shift", "night", "day", "store", "team", "senior", "general", "site", "department",
              "area", "assistant", "floor", "office", "project", "production", "warehouse")
# A stated place must name the jurisdiction answered ("I am a manager in Quebec." under CA-ON is
# answered with the caveat, not refused with the Ontario text).
PLACES = {"ontario": "CA-ON", "british columbia": "CA-BC", "bc": "CA-BC", "b.c": "CA-BC", "canada": "CA"}
# DESIGN 5.7, lead-in (#63): at most three filler words or phrases from a closed list, each followed
# by a comma, colon or space; any other lead-in ("My boss says") keeps the question answered.
LEAD_IN_WORDS = ("quick question", "hello", "okay", "well", "hey", "hi", "so", "um", "uh", "ok")
LEAD_IN = r"(?:(?:" + "|".join(LEAD_IN_WORDS) + r")\s*[,:]?\s+){{0,3}}"
SHAPE = (r"^\s*" + LEAD_IN + r"(?:i am|i'm|im|i work as)\s+(?:(?:currently|now)\s+)?(?:a|an)\s+"
         r"(?:(?:" + "|".join(QUALIFIERS) + r")\s+)?(?:{roles})"
         r"(?:\s+in\s+(?P<place>b\.c\.|[a-z]+(?: [a-z]+){{0,3}}\.)|\s*\.)"
         r"\s+(?P<question>[^.?!;]+\?)\s*$")
OWN_QUESTION = re.compile(r"(?:am i owed|do i get|am i entitled to|am i eligible for)\s+(?:paid\s+)?"
                          r"(?:(?:daily|weekly)\s+)?overtime(?:\s+pay)?"
                          r"(?:\s+after\s+(?:working\s+)?\d{1,3}\s+hours"
                          r"(?:\s+(?:a|in\s+a)\s+(?:day|week))?)?\?")

ON_S8B = {"citation": "O. Reg. 285/01, s. 8(b)", "url": "https://www.ontario.ca/laws/regulation/010285"}
BC_S34F = {"citation": "B.C. Reg. 396/95, s. 34(f)",
           "url": "https://www.bclaws.gov.bc.ca/civix/document/id/complete/statreg/396_95"}
CLC_S167_2A = {"citation": "Canada Labour Code, s. 167(2)(a)",
               "url": "https://laws-lois.justice.gc.ca/eng/acts/L-2/section-167.html"}

EXEMPTIONS = {  # (topic answered from, jurisdiction) -> (provision excluding the role, role words)
    ("overtime_weekly", "CA-ON"): (ON_S8B, ONTARIO_ROLES),
    ("overtime_weekly", "CA-BC"): (BC_S34F, BC_ROLES),
    ("overtime_daily", "CA-BC"): (BC_S34F, BC_ROLES),
    ("overtime_weekly", "CA"): (CLC_S167_2A, CLC_ROLES),
    ("overtime_daily", "CA"): (CLC_S167_2A, CLC_ROLES),
    # DESIGN 5.14: the averaging rules sit in the Part or Division these provisions exclude
    # (ESA Part VIII, BC ESA Part 4, CLC Division I), so the same entries apply.
    ("overtime_averaging", "CA-ON"): (ON_S8B, ONTARIO_ROLES),
    ("overtime_averaging", "CA-BC"): (BC_S34F, BC_ROLES),
    ("overtime_averaging", "CA"): (CLC_S167_2A, CLC_ROLES),
}


def stated_exemption(question: str, topic: str, jurisdiction: str) -> dict | None:
    """The excluding provision when the question states an excluded role for this cell, else None."""
    entry = EXEMPTIONS.get((topic, jurisdiction))
    if entry is None:
        return None
    ref, roles = entry
    text = without_format_characters(question).casefold().replace("\u2019", "'")
    shape = re.match(SHAPE.format(roles="|".join(roles)), text)
    if shape is None:
        return None
    place = shape.group("place")
    if place is not None and PLACES.get(place.rstrip(".")) != jurisdiction:
        return None
    question_part = re.sub(r"\s+", " ", shape.group("question").strip())
    return ref if OWN_QUESTION.fullmatch(question_part) else None


# DESIGN 5.10: a role taken from the employee record (the caller's assertion of a recorded fact),
# limited to the role words of the table above; the free-text rule is not involved.
RECORD_ROLES = frozenset(word for _, roles in EXEMPTIONS.values() for word in roles)


def record_exemption(role: str, topic: str, jurisdiction: str) -> dict | None:
    """The excluding provision when the record's role is listed for this cell, else None."""
    if role not in RECORD_ROLES:
        raise ValueError(f"role must be one of {sorted(RECORD_ROLES)}")
    entry = EXEMPTIONS.get((topic, jurisdiction))
    if entry is None:
        return None
    ref, roles = entry
    return ref if role in roles else None
