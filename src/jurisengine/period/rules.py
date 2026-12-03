"""Read each threshold, cap, rate and ratio from the cited section's text (DESIGN 5.20).

Nothing here states a figure of law: each reader is a wording and a section ID, and the value is
whatever number the in-force text holds on the as-of date. A text without the wording refuses
RULE_NOT_READ:<section>, so a changed statute stops the calculation."""
import re
from dataclasses import dataclass
from datetime import date

from .refusal import Refusal
from .sections import CITATION, text

# English number words, so "eight hours in a day" (CLC s. 169(1)(a)) reads as a number
_UNITS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9,
          "ten": 10, "eleven": 11, "twelve": 12}
_TENS = {"twenty": 20, "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60}
_NUMBER = (r"(\d+(?:\.\d+)?|(?:" + "|".join(_TENS) + r")(?:-(?:" + "|".join(_UNITS) + r"))?|"
           + "|".join(_UNITS) + r")")
# the multiple wordings the cited sections use; the words are the text's, the values their meaning
_MULTIPLE_WORDS = {"one and one-half": 1.5, "1 1/2": 1.5, "double": 2.0}
_MULTIPLE = "(" + "|".join(re.escape(w) for w in _MULTIPLE_WORDS) + ")"

# name -> (section ID, wording with {N} for a number or {M} for a multiple)
READERS = {
    "CA-ON": {
        "weekly": ("on-esa-2000:s22(1)", "in excess of {N} hours in each work week"),
        "rate": ("on-esa-2000:s22(1)", "{M} times"),
    },
    "CA-BC": {
        "daily": ("bc-esa-1996:s40(1)", "over {N} hours a day"),
        "daily_rate": ("bc-esa-1996:s40(1)(a)", "{M} times the employee's regular wage"),
        "double": ("bc-esa-1996:s40(1)(b)", "for any time over {N} hours"),
        "double_rate": ("bc-esa-1996:s40(1)(b)", "{M} the employee's regular wage"),
        "weekly": ("bc-esa-1996:s40(2)", "over {N} hours a week"),
        "weekly_rate": ("bc-esa-1996:s40(2)", "{M} times the employee's regular wage"),
        "cap": ("bc-esa-1996:s40(3)", "only the first {N} hours worked by an employee in each day are counted"),
    },
    "CA": {
        "daily": ("ca-clc-1985:s169(1)(a)", "{N} hours in a day"),
        "weekly": ("ca-clc-1985:s169(1)(a)", "{N} hours in a week"),
        "rate": ("ca-clc-1985:s174(1)(a)", "not less than {M} times"),
    },
    "CA-AB": {
        "daily": ("ab-esc-2000:s21(a)", "in excess of {N} on each work day"),
        "weekly": ("ab-esc-2000:s21(b)", "in excess of {N} hours in the work week"),
        "rate": ("ab-esc-2000:s22(1)", "at least {N} times"),
    },
}
AVERAGING = {  # Ontario s. 22(2): the period's least and greatest number of weeks
    "least_weeks": ("on-esa-2000:s22(2)", "periods of {N} or more consecutive weeks"),
    "most_weeks": ("on-esa-2000:s22(2)(b)", "does not exceed {N} weeks"),
}
TIME_OFF = {  # hours of time off per overtime hour, where the text states one (DESIGN 5.20 Rule 7)
    "CA-ON": ("on-esa-2000:s22(7)", "{M} hours of paid time off work for each hour of overtime worked"),
    "CA": ("ca-clc-1985:s174(1)(b)", "not less than {M} hours of time off with pay for each hour of overtime"),
}


@dataclass(frozen=True)
class Rule:
    name: str
    value: float
    span: str        # the wording as it stands in the text, quoted in the output
    section_id: str
    source: str      # the section's text the value was read from

    @property
    def citation(self) -> str:
        return CITATION[self.section_id]


def read(ports, name: str, reader: tuple[str, str], as_of: date) -> Rule:
    section_id, wording = reader
    source = text(ports, section_id, as_of)
    pattern = re.escape(wording).replace(r"\{N\}", _NUMBER).replace(r"\{M\}", _MULTIPLE)
    match = re.search(pattern, source, re.IGNORECASE)
    if match is None:
        raise Refusal(f"RULE_NOT_READ:{section_id}", {"section_id": section_id, "rule": name, "wording": wording})
    return Rule(name, _value(match.group(1)), match.group(0), section_id, source)


def read_all(ports, jurisdiction: str, as_of: date) -> dict[str, Rule]:
    return {name: read(ports, name, reader, as_of) for name, reader in READERS[jurisdiction].items()}


def rate_key(rule: Rule) -> str:
    """The output's key for hours at a rate, e.g. "1.5" or "2"."""
    return f"{rule.value:g}"


def _value(token: str) -> float:
    word = token.casefold()
    if word in _MULTIPLE_WORDS:
        return _MULTIPLE_WORDS[word]
    if re.fullmatch(r"\d+(?:\.\d+)?", word):
        return float(word)
    tens, _, unit = word.partition("-")
    if tens in _TENS:
        return float(_TENS[tens] + _UNITS.get(unit, 0))
    return float(_UNITS[word])
