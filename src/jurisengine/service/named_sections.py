"""Sections a question names by number, and which of them the governing law lacks (DESIGN 5.15).

A reference is `section`, `sections`, `s.` or `ss.` (not after a letter, digit or full stop, so "U.S. 200" is not one; `sec.` is not read, because it also abbreviates "second") followed by a number such as `22`,
`47.1` or `74.14`; bracketed parts after it (`(1)`, `(a)`) are ignored, because the check is on the
section. After a plural word (`sections`, `ss.`) a list is read: "ss. 22 and 999", "sections 22,
23 or 999". After a singular word only one number is read, so "section 22 and 44 hours" names 22
alone. A bare number is never a section ("after 44 hours")."""
import re
from collections.abc import Callable, Iterable
from datetime import date

from .retrieval import fold
from .validator import SectionRef

_KEYWORD = re.compile(r"(?<![a-z0-9.])(sections|ss\.|section|s\.)\s*")  # not "U.S."; no "sec." ("a second")
_NUMBER = re.compile(r"(\d+(?:\.\d+)*)(?:\s*\([0-9a-z.]+\))*")
_JOIN = re.compile(r"\s*(?:,\s*(?:and|or)\s+|,\s*|\s+and\s+|\s+or\s+)")
_PLURAL = {"sections", "ss."}


def named_sections(question: str) -> list[str]:
    """Every section number the question names, in order, each once."""
    text, found = fold(question), []
    for keyword in _KEYWORD.finditer(text):
        number = _NUMBER.match(text, keyword.end())
        while number:
            if number.group(1) not in found:
                found.append(number.group(1))
            join = _JOIN.match(text, number.end()) if keyword.group(1) in _PLURAL else None
            number = _NUMBER.match(text, join.end()) if join else None
    return found


def absent_sections(numbers: Iterable[str], instrument_ids: Iterable[str],
                    lookup: Callable[[str], SectionRef | None], as_of: date) -> list[str]:
    """The numbers no listed instrument has as a section in force on `as_of`."""
    ids = list(instrument_ids)
    return [n for n in numbers if not any(_in_force(lookup(f"{i}:s{n}"), as_of) for i in ids)]


def _in_force(ref: SectionRef | None, as_of: date) -> bool:
    """The validator's rule (validator._in_force): started on or before `as_of`, not yet ended."""
    if ref is None or ref.in_force_from is None or ref.in_force_from > as_of:
        return False
    return ref.in_force_to is None or as_of < ref.in_force_to
