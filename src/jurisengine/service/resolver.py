"""Combine the scope-rule verdicts into one resolution (DESIGN sections 5.1 and 5.3)."""
from dataclasses import dataclass
from datetime import date

from .facts import Facts
from .scope_rules import CLARIFY, NO_WORK_CLARIFY, RULES, Verdict, work_set

UNRESOLVED = "JURISDICTION_UNRESOLVED"


@dataclass(frozen=True)
class Resolution:
    jurisdiction: str | None
    reason: str | None  # None when resolved
    considered: tuple[str, ...]  # scope_rule codes that applied or were candidates
    clarify: tuple[str, ...] = ()  # clarifying-fact codes, only when unresolved (5.3 rule 3)
    answered: tuple[tuple[str, bool], ...] = ()  # record answers that settled a candidate (5.30 rule 1)


def resolve(facts: Facts, as_of: date, period_from: date | None = None,
            answered: tuple[tuple[str, bool], ...] = ()) -> Resolution:
    """Resolve over the period [period_from, as_of]; without period_from, the day as_of.
    `answered` holds the clarifying facts the record states (DESIGN 5.30 rule 1)."""
    start = period_start(as_of, period_from)
    if not work_set(facts, as_of, start):
        return Resolution(None, UNRESOLVED, (), (NO_WORK_CLARIFY,))
    raw = {code: rule(facts, as_of, start) for code, (_, rule) in RULES.items()}
    verdicts, used = _settle(raw, dict(answered))
    if verdicts["federal_work"] is Verdict.APPLIES:
        fact = CLARIFY["federal_work"]
        return Resolution("CA", None, ("federal_work",), (), ((fact, used[fact]),) if fact in used else ())
    engaged = tuple(code for code, v in verdicts.items() if v is not Verdict.NO)
    applies = [code for code in engaged if verdicts[code] is Verdict.APPLIES]
    if len(applies) == 1 and len(engaged) == 1:
        return Resolution(RULES[applies[0]][0], None, engaged, (), tuple(used.items()))
    return Resolution(None, UNRESOLVED, engaged, _clarify(verdicts, applies), tuple(used.items()))


def _settle(verdicts: dict[str, Verdict], answered: dict[str, bool]):
    """A candidate whose clarifying fact the record answers takes that answer: true applies, false
    does not (5.3 rule 3: the caller adds the fact to the record and asks again). Only a candidate
    moves; a rule that applies or does not is never changed by an answer."""
    settled, used = dict(verdicts), {}
    for code, verdict in verdicts.items():
        fact = CLARIFY.get(code)
        if verdict is Verdict.CANDIDATE and fact in answered:
            settled[code] = Verdict.APPLIES if answered[fact] else Verdict.NO
            used[fact] = answered[fact]
    return settled, used


def period_start(as_of: date, period_from: date | None) -> date:
    """First day of the period; period_from must not be after as_of (DESIGN 5.3)."""
    if period_from is not None and period_from > as_of:
        raise ValueError(f"period_from {period_from} is after as_of {as_of}")
    return as_of if period_from is None else period_from


def _clarify(verdicts: dict[str, Verdict], applies: list[str]) -> tuple[str, ...]:
    """One fact per candidate rule. When two statutes already apply (dual jurisdiction), no
    provincial fact picks one; only federal status can still settle it (all federal -> CA)."""
    if len(applies) >= 2:
        return ("federal_work",) if verdicts["federal_work"] is Verdict.CANDIDATE else ()
    # a rule with no clarify entry (place_of_work, 5.1) asks nothing: no modelled fact settles it
    asks = [CLARIFY[code] for code, v in verdicts.items() if v is Verdict.CANDIDATE and code in CLARIFY]
    return tuple(dict.fromkeys(asks))  # one question per fact, in rule order
