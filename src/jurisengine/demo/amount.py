"""The demo page's amount (DESIGN 5.10): arithmetic on the record's hours and the texts of the
answer's cited sections. Every threshold, cap and rate is read from a cited text; none is written
here. The amount is shown outside the validated answer (review #38 B6)."""
import re
from collections.abc import Callable
from dataclasses import dataclass
from typing import TypeVar

T = TypeVar("T")

_WORDS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8,
          "nine": 9, "ten": 10, "eleven": 11, "twelve": 12, "twenty": 20, "thirty": 30, "forty": 40,
          "fifty": 50, "sixty": 60}
_TENS = ("twenty", "thirty", "forty", "fifty", "sixty")
_NUMBER = (r"(\d+|(?:" + "|".join(_TENS) + r")(?:[- ](?:one|two|three|four|five|six|seven|eight|nine))?"
           r"|" + "|".join(w for w in _WORDS if w not in _TENS) + r")")
_WEEKLY = re.compile(r"\b" + _NUMBER + r" hours (?:a|per|in a|in each work|in the work) week\b")
# the daily wordings of the cited overtime sections: BC s. 40(1) "over 8 hours a day",
# BC s. 35(1) "more than 8 hours a day", CLC s. 169(1)(a) "eight hours in a day",
# AB ESC s. 21(a) "in excess of 8 on each work day"
_DAILY = re.compile(r"\b(?:(?:over|more than) " + _NUMBER + r" hours a day|"
                    + _NUMBER + r" hours in a day|in excess of " + _NUMBER + r" on each work day)\b")
# AB ESC s. 21: the daily total or the weekly excess, "whichever is greater"
_GREATER = re.compile(r"\bwhichever is greater\b")
_CAP = re.compile(r"\bonly the first " + _NUMBER + r" hours worked by an employee in each day are counted\b")
_RATE = re.compile(r"\b(?:one and one-half|1 1/2|1\.5) times\b")  # 1.5: AB ESC s. 22(1)


def _value(token: str) -> int:
    if token.isdigit():
        return int(token)
    parts = re.split(r"[- ]", token)
    return sum(_WORDS[p] for p in parts)


def _first(pattern: re.Pattern, text: str) -> int | None:
    match = pattern.search(text.casefold())
    return _value(match.group(1)) if match else None


def weekly_threshold(text: str) -> int | None:
    """The first weekly hours figure, in digits or words; a daily figure is never taken."""
    return _first(_WEEKLY, text)


def daily_threshold(text: str) -> int | None:
    """The first daily hours figure, in any of the cited sections' wordings."""
    match = _DAILY.search(text.casefold())
    if match is None:
        return None
    return _value(next(g for g in match.groups() if g is not None))


def daily_count_cap(text: str) -> int | None:
    """BC ESA s. 40(3): only the first N hours of each day count toward the weekly total. Matches
    that subsection's exact wording only; no other ingested statute has such a rule."""
    return _first(_CAP, text)


def rate_multiple(text: str) -> float | None:
    """1.5 when the text states one and one-half times; time off in hours is not a rate."""
    return 1.5 if _RATE.search(text.casefold()) else None


@dataclass(frozen=True)
class Amount:
    worked: float
    counted: float
    threshold: int
    threshold_citation: str
    owed: float
    rate: float | None
    rate_citation: str | None
    capped: bool       # a cited section limits the hours counted per day
    cap: int | None    # that limit, e.g. 8 (BC s. 40(3))
    threshold_text: str  # the threshold provision's text, quoted on the card
    prescribed: bool   # the cited text allows another threshold to be prescribed
    daily_note: bool   # a day exceeds a cited daily threshold that no cited text says how to combine
    daily_threshold: int | None  # the cited daily threshold, when one is stated
    daily_excess: float | None   # hours above it, summed over the days; None when not computed
    weekly_excess: float         # counted hours minus the weekly threshold, never below zero
    rule: str          # "weekly", "greater" (AB ESC s. 21) or "daily_plus_weekly" (BC s. 40(3))
    rule_citation: str | None  # the cited section that states the rule; None for "weekly"


def _find(cited: list[tuple[str, str]],
          read: Callable[[str], T | None]) -> tuple[T | None, str | None, str]:
    """The first cited section from which `read` gets a value: (value, citation, text)."""
    for citation, text in cited:
        value = read(text)
        if value is not None:
            return value, citation, text
    return None, None, ""


def _greater(text: str) -> bool | None:
    return True if _GREATER.search(text.casefold()) else None


def compute_amount(days: list[float], cited: list[tuple[str, str]]) -> Amount | None:
    """days: hours per day for one week; cited: (citation, text) in the answer's citation order.
    None when no cited text states a weekly threshold."""
    threshold, threshold_citation, threshold_text = _find(cited, weekly_threshold)
    if threshold is None or threshold_citation is None:
        return None
    rate, rate_citation, _ = _find(cited, rate_multiple)
    cap, cap_citation, _ = _find(cited, daily_count_cap)
    daily, _, _ = _find(cited, daily_threshold)
    _, greater_citation, _ = _find(cited, _greater)
    # two decimals: float sums of fractional hours (8.1 + ...) otherwise show noise on the card
    counted = round(sum(min(d, cap) for d in days) if cap is not None else sum(days), 2)
    weekly_excess = round(max(0, counted - threshold), 2)
    daily_excess = round(sum(max(0, d - daily) for d in days), 2) if daily is not None else None
    # DESIGN 5.10 (14 Nov 2026): daily hours are owed only where a cited text says how they combine
    if daily_excess is not None and greater_citation is not None:
        rule, rule_citation, owed = "greater", greater_citation, max(daily_excess, weekly_excess)
    elif daily_excess is not None and cap is not None and cap == daily:
        rule, rule_citation, owed = "daily_plus_weekly", cap_citation, round(daily_excess + weekly_excess, 2)
    else:
        rule, rule_citation, owed = "weekly", None, weekly_excess
    return Amount(worked=round(sum(days), 2), counted=counted, threshold=threshold,
                  threshold_citation=threshold_citation, owed=owed,
                  rate=rate, rate_citation=rate_citation, capped=cap is not None, cap=cap,
                  threshold_text=threshold_text,
                  prescribed="prescribed" in threshold_text,
                  daily_note=rule == "weekly" and daily is not None and any(d > daily for d in days),
                  daily_threshold=daily, daily_excess=daily_excess if rule != "weekly" else None,
                  weekly_excess=weekly_excess, rule=rule, rule_citation=rule_citation)
