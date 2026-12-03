"""Run every integrity check and render one PASS/FAIL line each (DESIGN section 4)."""
from collections.abc import Callable, Mapping, Sequence
from datetime import date

from ..service.topics import load_topic_rules
from .cells import check_cells
from .common import Snapshot
from .corpus import Lists, check_corpus
from .events import check_events
from .licences import check_licences
from .locales import check_locales
from .questions import check_questions
from .terms import check_concept_scope, check_terms

Locales = Mapping[str, Mapping[str, str]]


def _checks(as_of: date, locales: Locales, term_pairs: Sequence[Mapping[str, str]] | None,
            section_lists: Lists | None, concepts: Sequence[Mapping[str, str]] | None = None
            ) -> list[tuple[str, Callable[[Snapshot], list[str]]]]:
    checks = [
        ("check_cells", lambda s: check_cells(s, as_of)),
        ("check_questions", check_questions),
        ("check_events", check_events),
        ("check_locales", lambda s: check_locales(s, locales)),
        ("check_licences", check_licences),
    ]
    if term_pairs is not None:  # DESIGN 4, check 6: run when a term pair file is given (5.13)
        rules = load_topic_rules("en")
        english = locales.get("en", {})
        checks.append(("check_terms", lambda s: check_terms(s, term_pairs, rules) + (  # 5.18: and the concept rows
            check_concept_scope(s, concepts, english, rules) if concepts is not None else [])))
    if section_lists is not None:  # DESIGN 4, check 7: run when the section lists are given
        checks.append(("check_corpus", lambda s: check_corpus(s, section_lists)))
    return checks


def run_checks(snapshot: Snapshot, locales: Locales, as_of: date,
               term_pairs: Sequence[Mapping[str, str]] | None = None,
               section_lists: Lists | None = None,
               concepts: Sequence[Mapping[str, str]] | None = None) -> tuple[list[str], bool]:
    """Return the report lines and whether every check passed."""
    lines: list[str] = []
    ok = True
    for name, check in _checks(as_of, locales, term_pairs, section_lists, concepts):
        problems = sorted(check(snapshot))  # same order whatever the row source (DESIGN 4)
        if problems:
            ok = False
            noun = "problem" if len(problems) == 1 else "problems"
            lines.append(f"FAIL {name}: {len(problems)} {noun}")
            lines += [f"  {p}" for p in problems]
        else:
            lines.append(f"PASS {name}")
    return lines, ok
