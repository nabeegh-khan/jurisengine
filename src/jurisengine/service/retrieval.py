"""BM25 ranking and term matching for the in-memory adapter (DESIGN D9). The Postgres
adapter ranks with full-text search instead; both run inside the D1 filter."""
import math
import re
import unicodedata

RIGHT_QUOTE = "\u2019"  # typographic apostrophe, folded to the straight one
_WORD = re.compile(r"[a-z0-9]+")
STOPWORDS = frozenset("""a an and are am as at be by can do does for from get got have how i if in
into is it its me my of on or our per so than that the their them then there this to under
up was we what when where which who will with you your many much any after over owed""".split())


def without_format_characters(text: str) -> str:
    """The text without invisible format characters (Unicode category Cf: zero-width space and
    joiners, word joiner, byte order mark, soft hyphen), which pasted text can carry (DESIGN 5.17)."""
    return "".join(c for c in text if unicodedata.category(c) != "Cf")


def fold(text: str) -> str:
    """Lowercase with accents and format characters removed (NFKD, combining marks dropped), so
    "supplémentaires" stays one word instead of splitting at "é" (DESIGN 5.5, 5.17)."""
    decomposed = unicodedata.normalize("NFKD", without_format_characters(text).lower().replace(RIGHT_QUOTE, "'"))
    return "".join(c for c in decomposed if not unicodedata.combining(c))


def terms(text: str) -> set[str]:
    """Folded content words; a trailing plural 's' is dropped ("hours" -> "hour")."""
    return {w for w in (_normal(w) for w in _WORD.findall(fold(text))) if w}


def score(query_terms: set[str], text: str) -> int:
    return len(query_terms & terms(text))


def tokens(text: str) -> list[str]:
    """Like terms(), but keeps repeats, for term frequency."""
    return [w for w in (_normal(w) for w in _WORD.findall(fold(text))) if w]


def _normal(word: str) -> str:
    """Drop stopwords; drop a trailing plural 's' from longer words ("hours" -> "hour")."""
    if word in STOPWORDS:
        return ""
    return word[:-1] if len(word) > 3 and word.endswith("s") and not word.endswith("ss") else word


class Bm25:
    """Okapi BM25 over a fixed set of documents (k1 = 1.2, b = 0.75). Length
    normalisation keeps long definition lists from outranking focused provisions."""

    def __init__(self, docs: dict[str, str], k1: float = 1.2, b: float = 0.75):
        self._tf = {doc_id: _counts(tokens(text)) for doc_id, text in docs.items()}
        self._len = {doc_id: sum(c.values()) for doc_id, c in self._tf.items()}
        self._avg = (sum(self._len.values()) / len(self._len)) if self._len else 0.0
        self._df: dict[str, int] = {}
        for counts in self._tf.values():
            for term in counts:
                self._df[term] = self._df.get(term, 0) + 1
        self._k1, self._b = k1, b

    def rank(self, query_terms: set[str]) -> list[tuple[str, float]]:
        scored = [(doc_id, self._score(doc_id, query_terms)) for doc_id in self._tf]
        return sorted((p for p in scored if p[1] > 0), key=lambda p: (-p[1], p[0]))

    def _score(self, doc_id: str, query_terms: set[str]) -> float:
        counts, length, n = self._tf[doc_id], self._len[doc_id], len(self._tf)
        total = 0.0
        for term in query_terms & counts.keys():
            df = self._df[term]
            idf = math.log(1 + (n - df + 0.5) / (df + 0.5))
            tf = counts[term]
            total += idf * tf * (self._k1 + 1) / (tf + self._k1 * (1 - self._b + self._b * length / self._avg))
        return total


def _counts(words: list[str]) -> dict[str, int]:
    out: dict[str, int] = {}
    for w in words:
        out[w] = out.get(w, 0) + 1
    return out
