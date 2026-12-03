"""Recognise the provision marker at the start of a line."""
import re
from dataclasses import dataclass

SECTION = re.compile(r"(\d+(?:\.\d+)*)(?:\s+(.*))?")
SUBSECTION = re.compile(r"\((\d+(?:\.\d+)*)\)\s*(.*)")  # (2), (1.1), (2.0.1): any depth
LETTER = re.compile(r"\(([a-z]+(?:\.\d+)?)\)\s*(.*)")
ROMAN = re.compile(r"[ivx]+(?:\.\d+)?")  # subclause numerals, (ii.1) inserted (DESIGN 3.4 rule 4)


@dataclass(frozen=True)
class Marker:
    kind: str  # section | subsection | letter
    number: str
    rest: str


def match_marker(line: str) -> Marker | None:
    for kind, pattern in (("section", SECTION), ("subsection", SUBSECTION),
                          ("letter", LETTER)):
        m = pattern.fullmatch(line)
        if m:
            return Marker(kind, m.group(1), (m.group(2) or "").strip())
    return None


def opens_clause(token: str, open_clause: str | None) -> bool:
    """A letter marker opens a clause only if it follows the open clause.

    `(a)` opens the first clause; `(a.1)` follows `(a)` and `(a.2)` follows `(a.1)`,
    but `(a.1)` never follows `(a.2)`; otherwise only the next letter does, so
    `(i)` inside `(c)` is a subclause but follows `(h)`.
    """
    letter, _, suffix = token.partition(".")
    if len(letter) != 1:
        return False
    if open_clause is None:
        return letter == "a" and not suffix
    current, _, current_suffix = open_clause.partition(".")
    if suffix:
        return letter == current and _suffix_after(suffix, current_suffix)
    return letter == chr(ord(current) + 1)


def _suffix_after(suffix: str, previous: str) -> bool:
    """An inserted suffix follows the previous one when it is greater read as a decimal
    fraction (`.01` < `.02` < `.1` < `.11` < `.2`: BC ESA s. 127(2) has (b.01), (b.02),
    (b.1); Alberta ESC s. 138(1) has (d.1), (d.11), (d.2)), or when, with no leading
    zero, it is the next integer (`.10` after `.9`, an assumption: no corpus file has
    it). So `.11` or `.10` after `.2` is still an error. No suffix (the clause itself)
    comes before every suffix."""
    if not previous:
        return True
    as_fraction = float("0." + suffix) > float("0." + previous)
    next_integer = not suffix.startswith("0") and not previous.startswith("0") and int(suffix) == int(previous) + 1
    return as_fraction or next_integer


def inserted_in_order(token: str, last: str | None) -> bool:
    """A suffixed subclause (`(ii.1)`) follows its own base or an earlier suffix of it.

    Unsuffixed numerals are not ordered here (rule 4 of DESIGN 3.4)."""
    base, _, suffix = token.partition(".")
    if not suffix:
        return True
    if last is None:
        return False
    last_base, _, last_suffix = last.partition(".")
    return last_base == base and _suffix_after(suffix, last_suffix)


def is_roman(token: str) -> bool:
    return ROMAN.fullmatch(token) is not None


ROMAN_VALUES = {"i": 1, "v": 5, "x": 10}  # subclause numerals use i, v, x only (rule 4)


def roman_value(token: str) -> int:
    """Value of a lower-case roman numeral (subtractive notation); a `.n` suffix is ignored."""
    token = token.partition(".")[0]
    total = 0
    for here, after in zip(token, token[1:] + " "):
        value = ROMAN_VALUES[here]
        total += -value if after != " " and ROMAN_VALUES[after] > value else value
    return total
