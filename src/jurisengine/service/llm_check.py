"""The check on every model output (DESIGN 5.23, D3 extended): returns the first reason code
that rejects it, or None. Code composes the final text; this module only judges."""
import json
import re

from .generator import Retrieved
from ..grounding import ungrounded_numbers
from .foreign_law import mentions_foreign_law, names_foreign_statute
from .jurisdiction_names import foreign_names
from .validator import content_problems

MAX_CHARS = 600
JURISDICTION_CODE = re.compile(r"(?<![\w-])CA(?:-[A-Z]{2})?(?![\w-])")  # the reader sees names (5.34)
_FENCE = re.compile(r"^```(?:json)?\s*(.*?)\s*```$", re.DOTALL)


def parse_reply(content: str) -> tuple[str, list[str]] | None:
    """(answer, cited) from the model's JSON, a code fence allowed; None when not that shape."""
    fenced = _FENCE.match(content.strip())
    try:
        data = json.loads(fenced.group(1) if fenced else content)
    except (ValueError, RecursionError):
        return None
    if not isinstance(data, dict):
        return None
    sentences, cited = data.get("answer"), data.get("cited")
    if not isinstance(sentences, str) or not isinstance(cited, list):
        return None
    if not all(isinstance(c, str) for c in cited):
        return None
    return sentences, cited


def sentences_problem(sentences: str) -> str | None:
    if not sentences.strip() or len(sentences) > MAX_CHARS or "\n" in sentences or "\r" in sentences:
        return "bad_output"
    return None


def cited_problem(cited: list[str], gated: list[Retrieved]) -> str | None:
    ids = {h.section_id for h in gated}
    if not cited or any(c not in ids for c in cited):
        return "cited_outside_set"
    return None


# Number words (DESIGN 5.23): the D3 rule sees digits only. A number written in words passes when
# the gated sections write the same word ("one and one-half times") or its digits appear in a
# gated section or a computed value ("three months" beside "3 consecutive months"). A compound
# ("forty-four") is checked word by word (40, 4): a known limit, stated in 5.23.
_UNITS = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen " \
         "sixteen seventeen eighteen nineteen".split()
NUMBER_WORDS = {**{w: str(i) for i, w in enumerate(_UNITS)},
                **{w: str(10 * i) for i, w in enumerate("twenty thirty forty fifty sixty seventy eighty ninety".split(), 2)},
                "hundred": "100", "thousand": "1000", "dozen": "12",
                "half": None, "twice": None, "double": None, "triple": None}


def ungrounded_number_words(sentences: str, texts: list[str]) -> list[str]:
    joined = " ".join(texts)
    words = set(re.findall(r"[a-z]+", joined.casefold()))
    digits = set(re.findall(r"\d+", joined))
    return [w for w in re.findall(r"[a-z]+", sentences.casefold())
            if w in NUMBER_WORDS and w not in words and NUMBER_WORDS[w] not in digits]


_QUOTED = re.compile(r'"([^"]+)"|“([^”]+)”')


_MARKS = str.maketrans({"’": "'", "‘": "'", "“": '"', "”": '"'})


def _plain(text: str) -> str:
    """Typographic quotes and apostrophes as straight ones (the corpus writes ’ and “ ”, a model
    writes ' and "), whitespace collapsed, case ignored (verifier pass 1 on #191, E1)."""
    return " ".join(text.translate(_MARKS).split()).casefold()


def _span(raw: str) -> str:
    """A quoted span without an ellipsis at either end (... or …) or punctuation before the closing mark."""
    return raw.strip().lstrip(".… ").rstrip(".…,;:!? ")  # any mix at the end: "pay.," "pay...," (delta on #191)


def invented_quotes(sentences: str, texts: list[str]) -> list[str]:
    """Spans the sentences put in double quotes (straight or curly) that appear in none of the gated
    texts (#184 (2): D3's verbatim rule reads the template's quote lines only). Compared after
    _plain on both sides, as a substring, not word-bounded."""
    law = [_plain(t) for t in texts]
    spans = [_span(a or b) for a, b in _QUOTED.findall(sentences)]
    return [s for s in spans if s and not any(_plain(s) in t for t in law)]


def sentence_problem(sentences: str, labels: list[str], texts: list[str], jurisdiction: str,
                     computed: list[str]) -> str | None:
    """The checks on the model's own sentences: numbers (digits and words) against the gated
    texts and computed values; jurisdiction names and law outside Canada."""
    if (ungrounded_numbers(sentences, labels, texts + computed)
            or ungrounded_number_words(sentences, texts + computed)):
        return "ungrounded_number"
    if (foreign_names(sentences, jurisdiction) or mentions_foreign_law(sentences)
            or names_foreign_statute(sentences)):  # Canadian names; law outside Canada (5.19)
        return "foreign_jurisdiction"
    if JURISDICTION_CODE.search(sentences):
        return "jurisdiction_code"
    if invented_quotes(sentences, texts):
        return "content"
    return None


def composed_problem(text: str, sentences: str, cited: list[Retrieved], jurisdiction: str,
                     computed: dict[str, str]) -> str | None:
    """The sentence checks, then the pipeline's own D3 content rules over the composed text."""
    labels = [label for h in cited for label in (h.citation, h.section_id)]
    reason = sentence_problem(sentences, labels, [h.text for h in cited], jurisdiction,
                              list(computed.values()))
    if reason:
        return reason
    if content_problems(text, cited, computed.values()):
        return "content"
    return None
