"""Term rows (DESIGN 5.13, generalised by 5.18): the governing statute's English term and a term
in `lang` (`fr`: the French equivalent its source prints; `en`: the jurisdiction's own English
wording), read from data/terms/term_pair.csv, and the matcher that finds a row's term in a
question. A row belongs to one jurisdiction and routes to one topic ID."""
import csv
import re
from dataclasses import dataclass, fields
from pathlib import Path

from .retrieval import fold

TERMS_FILE = Path(__file__).resolve().parents[3] / "data" / "terms" / "term_pair.csv"
_WORD = re.compile(r"[a-z0-9]+")


@dataclass(frozen=True)
class TermPair:
    id: str
    jurisdiction: str
    instrument_id: str
    source_section: str
    source_citation: str
    term_en: str
    term: str
    lang: str  # en or fr (DESIGN 5.18)
    topic: str
    source_url: str
    read_date: str


COLUMNS = tuple(f.name for f in fields(TermPair))


def load_term_pairs(path: Path = TERMS_FILE) -> tuple[TermPair, ...]:
    """Every row, in file order; the header must be exactly the TermPair columns."""
    with Path(path).open(encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        if tuple(reader.fieldnames or ()) != COLUMNS:
            raise ValueError(f"{path}: header must be {','.join(COLUMNS)}")
        return tuple(TermPair(**row) for row in reader)


def match_pairs(question: str, pairs, jurisdiction: str) -> list[TermPair]:
    """The jurisdiction's pairs whose term occurs in the question as consecutive whole
    words, in file order. No substring and no fuzzy matching."""
    return [p for p in pairs if p.jurisdiction == jurisdiction and contains_term(question, p.term)]


def contains_term(text: str, term: str) -> bool:
    """The term's folded words occur in the text as consecutive whole words (the matcher's rule,
    also used by check_terms for the English term)."""
    return _contains(_words(text), _words(term))


def pair_topic(pairs: list[TermPair]) -> str | None:
    """The one topic the pairs route to; None for no pairs or pairs of two or more topics (5.5)."""
    topics = {p.topic for p in pairs}
    return topics.pop() if len(topics) == 1 else None


def _words(text: str) -> list[str]:
    """Folded words (5.5, item 3), a final s dropped from words longer than three letters,
    as retrieval.terms does; no stopwords are removed, so the words stay consecutive."""
    return [_singular(w) for w in _WORD.findall(fold(text))]


def _singular(word: str) -> str:
    return word[:-1] if len(word) > 3 and word.endswith("s") and not word.endswith("ss") else word


def _contains(words: list[str], phrase: list[str]) -> bool:
    n = len(phrase)
    return n > 0 and any(words[i:i + n] == phrase for i in range(len(words) - n + 1))
