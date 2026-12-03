"""The term-pair path of the answer pipeline (DESIGN 5.13): the topic a question gets when the
English rules give none, the trace entries, the retrieval query and its word count, and the notice.
Every function returns the English path's value unchanged when no pair matches."""
from datetime import date

from .retrieval import terms
from .terms import TermPair, match_pairs, pair_topic
from .topics import load_topic_rules, without_refined


def topic_and_pairs(question: str, ports, jurisdiction: str) -> tuple[str | None, list[TermPair]]:
    """The English rules' topics E and the governing jurisdiction's matching pairs, read together
    (DESIGN 5.13, step 1). The pairs are returned only when they decide the outcome, so a question
    the English path answers keeps its trace:
    - E empty: the pairs' one topic, or none (no pair, or pairs of two topics);
    - no pair: today's English result (one topic, or none when E is ambiguous);
    - both: the English topic when E and the pairs' topics are one topic; otherwise none, with
      the pairs, so the trace shows why the question is refused."""
    english = ports.topic_set(question)
    pairs = match_pairs(question, ports.term_pairs(), jurisdiction)
    if not english:
        return pair_topic(pairs), pairs
    one = next(iter(english)) if len(english) == 1 else None
    if not pairs or english | {p.topic for p in pairs} == {one}:
        return one, []
    return None, pairs


def matched_topics(question: str, ports, jurisdiction: str) -> list[str]:
    """Every topic the English rules and the jurisdiction's term pairs place the question in, in
    topic-ID order (DESIGN 5.16). Read only when the topic step gave no topic."""
    pairs = match_pairs(question, ports.term_pairs(), jurisdiction)
    matched = ports.topic_set(question) | {p.topic for p in pairs}
    return sorted(without_refined(matched, load_topic_rules("en")))  # refinement across paths (5.5)


def topic_step(topic: str | None, status: str | None, pairs: list[TermPair]) -> dict:
    step = {"step": "topic", "topic": topic, "cell_status": status}
    if pairs:  # only on the term-pair path, so English traces are unchanged (5.13)
        step["terms"] = [{"id": p.id, "term": p.term, "term_en": p.term_en,
                          "source_citation": p.source_citation} for p in pairs]
    return step


def retrieval_query(question: str, pairs: list[TermPair]) -> tuple[str, int | None]:
    """The question itself, or the English term of the first matching pair with every one of
    its content words needed for support (DESIGN 5.13, step 3)."""
    if not pairs:
        return question, None
    term = pairs[0].term_en
    return term, len(terms(term))


def search(method, query: str, jurisdiction: str, as_of: date, needed: int | None):
    """Call a Ports search; `needed` is passed only on the term-pair path."""
    if needed is None:
        return method(query, jurisdiction, as_of)
    return method(query, jurisdiction, as_of, needed=needed)


def term_notice(locale: dict[str, str], pairs: list[TermPair]) -> list[str]:
    """The term-pair notice, first among the caveats (DESIGN 5.13); none on the English path,
    and none for an English row (5.18): the question already uses the statute's own language."""
    if not pairs or pairs[0].lang != "fr":
        return []
    pair = pairs[0]
    return [locale["notice.term_pair"].format(term_fr=pair.term, term_en=pair.term_en,
                                              source=pair.source_citation)]
