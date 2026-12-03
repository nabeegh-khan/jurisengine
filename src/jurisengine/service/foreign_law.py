"""DESIGN 5.19 part 3, as redesigned after PR #120's reviews. Answered from data
(data/topic_rules/foreign_law.json):
- names_foreign_statute: does the question name or cite a foreign statute (FLSA, 29 USC 207,
  California Labor Code)? The pipeline refuses it, unless names_canadian_place says the question
  also names a Canadian place ("I used to work under the FLSA, now in Toronto"): then the statute
  is background and only the notice is added.
- mentions_foreign_law: does it mention a foreign place with a law word ("Texas law", "under US
  law", "the laws of the United States", "le droit americain")? The answer gets a notice. A notice
  cannot wrongly refuse a Canadian question, so this may be broad; "us" counts only after a word
  such as "under" (it is also a pronoun), and "law firm", "law school" are not mentions."""
import json
import re
from functools import lru_cache
from pathlib import Path

from .retrieval import fold

NAMES = Path(__file__).resolve().parents[3] / "data" / "topic_rules" / "foreign_law.json"
_EDGE_BEFORE, _EDGE_AFTER = r"(?<![a-z0-9.\-])", r"(?![a-z0-9\-])"


def _alternation(words) -> str:
    return "|".join(re.escape(fold(w)) for w in sorted(words, key=len, reverse=True))


def _bounded(body: str) -> re.Pattern:
    return re.compile(_EDGE_BEFORE + "(?:" + body + ")" + _EDGE_AFTER)


@lru_cache(maxsize=1)
def _data() -> dict:
    return json.loads(NAMES.read_text(encoding="utf-8"))


def _place(data: dict) -> str:
    """A foreign place, not followed by a word that makes it Canadian ("british" + "columbia")."""
    places, after = _alternation(data["places"]), _alternation(data["place_not_before"])
    return rf"(?:{places})(?!\s+(?:{after})(?![a-z]))"


@lru_cache(maxsize=1)
def _statute() -> re.Pattern:
    data = _data()
    place, codes = _place(data), _alternation(data["place_statute_words"])
    place_code = rf"{place}\s+(?:{codes})|(?:{codes})\s+of\s+(?:the\s+)?{place}"
    return _bounded("|".join([_alternation(data["statutes"]), place_code, *data["statute_patterns"]]))


@lru_cache(maxsize=1)
def _mention() -> re.Pattern:
    data = _data()
    places, laws = _alternation(data["places"]), _alternation(data["law_words"])
    law = rf"(?:{laws})(?!\s+(?:{_alternation(data['law_word_not_before'])})(?![a-z]))"
    us = rf"(?:{_alternation(data['words_before_us'])})\s+(?:the\s+)?us(?:\s+federal)?\s+{law}"
    place_law = rf"(?:{places})(?:\s+federal)?\s+{law}"
    place = _place(data)
    law_of_place = rf"(?:{laws})\s+of\s+(?:the\s+)?{place}"
    return _bounded("|".join([place_law, us, law_of_place, _alternation(data["french_mentions"])]))


@lru_cache(maxsize=1)
def _canadian() -> re.Pattern:
    return _bounded(_alternation(_data()["canadian_places"]))


_POSSESSIVE = re.compile(r"(?<=[a-z])'s(?![a-z])")


@lru_cache(maxsize=1)
def _upper_us() -> re.Pattern:
    """'US law' written with a capital US; the lower-case pronoun ('tell us law') never matches."""
    return re.compile(rf"(?<![A-Za-z.])U\.?S\.?(?:\s+[Ff]ederal)?\s+(?i:{_alternation(_data()['law_words'])})(?![A-Za-z])")


def _first(pattern: re.Pattern, question: str) -> str | None:
    """The first match on the folded question with possessives dropped ("California's" -> "california"),
    quoted as written in the question where the span can be found there."""
    match = pattern.search(_POSSESSIVE.sub("", fold(question)))
    if not match:
        return None
    original = re.search(re.escape(match.group(0)), question, re.IGNORECASE)
    return original.group(0) if original else match.group(0)


def names_foreign_statute(question: str) -> str | None:
    """The first foreign statute name or citation in the question, as written there, or None."""
    return _first(_statute(), question)


def mentions_foreign_law(question: str) -> str | None:
    """The first foreign-law mention (place with a law word, capital "US law", or a French form), or None."""
    found = _first(_mention(), question)
    if found is not None:
        return found
    if question == question.upper():  # all capitals: "US" may be the pronoun ("TELL US LAW")
        return None
    upper = _upper_us().search(question)
    return upper.group(0) if upper else None


def names_canadian_place(question: str) -> bool:
    """Whether the question names a Canadian place or Canadian statute."""
    return _first(_canadian(), question) is not None
