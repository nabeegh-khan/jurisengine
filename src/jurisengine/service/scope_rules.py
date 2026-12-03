"""One function per scope rule (DESIGN sections 5.1 and 5.3). Each returns
APPLIES, CANDIDATE (the statute is engaged but its test needs a judgement the
data cannot make) or NO. Each reads the work set over the period
[start, as_of]; residence and employer presence are read on as_of. No rule
reads hours (5.3 rule 1)."""
from datetime import date
from enum import Enum

from .facts import Facts, in_force


class Verdict(Enum):
    APPLIES = "applies"
    CANDIDATE = "candidate"
    NO = "no"


def work_set(facts: Facts, as_of: date, start: date | None = None) -> set[str]:
    return {e.location_jurisdiction for e in _in_period(facts, as_of, start)}


def federal_work(facts: Facts, as_of: date, start: date | None = None) -> Verdict:
    """CLC s. 167(1)(a)."""
    flags = [e.federal_work for e in _in_period(facts, as_of, start)]
    if flags and all(f is True for f in flags):
        return Verdict.APPLIES
    # some federal, or any unknown: the data cannot settle it (review #38 B5)
    return Verdict.CANDIDATE if any(f is not False for f in flags) else Verdict.NO


def work_location(facts: Facts, as_of: date, start: date | None = None) -> Verdict:
    """Ontario ESA 2000 s. 3(1): where the work is performed."""
    return _by_work_set(work_set(facts, as_of, start), "CA-ON")


def sufficient_connection(facts: Facts, as_of: date, start: date | None = None) -> Verdict:
    """BC ESA s. 3(1) as read by the Branch's interpretive guide, s. 3."""
    verdict = _by_work_set(work_set(facts, as_of, start), "CA-BC")
    if verdict is not Verdict.NO:
        return verdict
    return Verdict.CANDIDATE if _bc_temporary_assignment(facts, as_of) else Verdict.NO


def qc_als_s2(facts: Facts, as_of: date, start: date | None = None) -> Verdict:
    """Quebec ALS s. 2 (paraphrase in DECISIONS.md; text not ingested, D8)."""
    work = work_set(facts, as_of, start)
    employer_in_qc = _present(facts.presences, "CA-QC", as_of)
    if "CA-QC" in work:
        # Work in Quebec, wholly or partly: the Act applies when the employer is
        # present in Quebec; otherwise s. 2's general statement decides, and a
        # Quebec home office alone does not settle it (Court of Appeal, 5 Nov 2026; 5.3 rule 4).
        return Verdict.APPLIES if employer_in_qc else Verdict.CANDIDATE
    if work and employer_in_qc and _present(facts.residences, "CA-QC", as_of):
        return Verdict.APPLIES  # domiciled or resident in Quebec, working outside it
    return Verdict.NO


CLARIFY = {  # scope_rule code -> the clarifying fact a candidate asks for (5.3 rule 3)
    "federal_work": "federal_work",
    "work_location": "on_home_base",
    "sufficient_connection": "bc_connection",
    "qc_als_s2": "qc_employer_presence",
}
NO_WORK_CLARIFY = "work_location"  # no employment in the period: ask where the work is performed

def place_of_work(jurisdiction: str):
    """Prototype rule (DESIGN 5.1): applies when all the work is there, candidate when it
    is one of several. Used for a jurisdiction whose scope section has not been read; or
    has been read, states no territorial test and has no guidance on its reach read
    (Alberta, Code s. 2(1)); or whose text is not loaded (Prince Edward Island: s. 3 read,
    no territorial test of its own, text not licensed, D8). An assumption, not a reading of
    those statutes; a statute with its own territorial test gets its own rule when its
    corpus is loaded."""
    def rule(facts: Facts, as_of: date, start: date | None = None) -> Verdict:
        return _by_work_set(work_set(facts, as_of, start), jurisdiction)
    rule.__name__ = f"place_of_work_{jurisdiction[3:].lower()}"
    return rule


# jurisdictions on the prototype rule (see place_of_work): unread, no territorial test (CA-AB), or not loaded (CA-PE)
PROTOTYPE = ("CA-NL", "CA-PE", "CA-NS", "CA-NB", "CA-MB", "CA-SK", "CA-AB", "CA-YT", "CA-NT", "CA-NU")

RULES = {  # scope_rule code -> (jurisdiction it resolves to, rule)
    "federal_work": ("CA", federal_work),
    "work_location": ("CA-ON", work_location),
    "sufficient_connection": ("CA-BC", sufficient_connection),
    "qc_als_s2": ("CA-QC", qc_als_s2),
}
RULES.update({f"place_of_work_{j[3:].lower()}": (j, place_of_work(j)) for j in PROTOTYPE})


def _by_work_set(work: set[str], jurisdiction: str) -> Verdict:
    if work == {jurisdiction}:
        return Verdict.APPLIES
    return Verdict.CANDIDATE if jurisdiction in work else Verdict.NO


def _in_period(facts: Facts, as_of: date, start: date | None):
    """Events in force on any day of [start, as_of]; start defaults to as_of."""
    first = as_of if start is None else start
    return [e for e in facts.employments
            if e.effective_from <= as_of and (e.effective_to is None or e.effective_to > first)]


def _bc_temporary_assignment(facts: Facts, as_of: date) -> bool:
    """Hired in and resident in BC, working outside it: covered if the outside
    work is a temporary assignment, not if the contract is for work solely
    outside BC (guide, s. 3). Which it is, the data cannot say."""
    hired_in_bc = any(e.hired_in == "CA-BC" for e in facts.employments)
    resides = [r for r in facts.residences if r.kind == "residence"]
    return hired_in_bc and _present(resides, "CA-BC", as_of)


def _present(rows, jurisdiction: str, as_of: date) -> bool:
    return any(r.jurisdiction == jurisdiction and in_force(r, as_of) for r in rows)
