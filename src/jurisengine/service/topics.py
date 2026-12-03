"""Deterministic topic classification: the topic gate and the topic-cell check (DESIGN 5.5).

Rules are data, per language, in data/topic_rules/<lang>.json, checked in
order: a rule matches when every `all_of` term and at least one `any_of`
term occur in the folded question (lowercase, accents removed) as whole words
or phrases, a plural s allowed ("notice" matches "notices", not "noticed" or
"unnoticed"). A question must match exactly one topic (see classify); no topic
means the pipeline refuses with NO_SUPPORT."""
import json
import re
from pathlib import Path

from .retrieval import fold

RULES_DIR = Path(__file__).resolve().parents[3] / "data" / "topic_rules"


def load_topic_rules(lang: str) -> list[dict]:
    return json.loads((RULES_DIR / f"{lang}.json").read_text(encoding="utf-8"))


def load_fallbacks() -> dict[str, str]:
    """Topic that answers in a jurisdiction where this topic's rule is absent (DESIGN 5.6).
    Language-independent data: data/topic_rules/fallback.json."""
    return json.loads((RULES_DIR / "fallback.json").read_text(encoding="utf-8"))


def classify(question: str, rules: list[dict]) -> str | None:
    """The one topic the question is about, or None. Every rule is checked; a topic that
    `refines` another (daily overtime refines weekly) or several (averaging refines weekly and
    daily overtime, DESIGN 5.14) replaces them; two or more topics that
    remain mean the question is ambiguous, and it gets no topic (DESIGN 5.5)."""
    remaining = topic_set(question, rules)
    return remaining.pop() if len(remaining) == 1 else None


def topic_set(question: str, rules: list[dict]) -> set[str]:
    """Every topic the rules match after refinement: empty, one, or several (ambiguous). The
    term-pair path reads this set with the pairs' topics (DESIGN 5.13, step 1)."""
    text = fold(question)
    matched = {r["topic"]: r.get("refines") for r in rules
               if all(_has(text, t) for t in r["all_of"]) and any(_has(text, t) for t in r["any_of"])}
    return set(matched) - {parent for refines in matched.values() for parent in _parents(refines)}


def without_refined(topics: set[str], rules: list[dict]) -> set[str]:
    """The topics less any topic another of them refines (5.5), whatever path matched each:
    daily overtime from an English rule and weekly overtime from a term pair are one topic."""
    refines = {r["topic"]: r.get("refines") for r in rules}
    return set(topics) - {p for t in topics for p in _parents(refines.get(t))}


def _parents(refines: str | list[str] | None) -> list[str]:
    """The topics a rule refines: none, one (a string) or several (a list, DESIGN 5.14)."""
    if not refines:
        return []
    return [refines] if isinstance(refines, str) else list(refines)


def _has(text: str, term: str) -> bool:
    """The term as a whole word or phrase, a plural s allowed."""
    pattern = r"(?<![a-z0-9])" + re.escape(fold(term)) + r"s?(?![a-z0-9])"
    return re.search(pattern, text) is not None
