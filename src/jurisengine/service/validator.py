"""Citation validation (DESIGN D3). A citation is a section ID; it passes only if it
was retrieved for this query, resolves to a real section, belongs to the resolved
jurisdiction and is in force on the as-of date. The answer text passes only if every
number it states appears in a cited section (review #38 B6)."""
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import date

from ..grounding import nonverbatim_quotes, quotes_section, ungrounded_numbers


@dataclass(frozen=True)
class SectionRef:
    id: str
    jurisdiction: str
    in_force_from: date | None
    in_force_to: date | None


Lookup = Callable[[str], SectionRef | None]


def validate_citations(cited: Iterable[str], retrieved: set[str], lookup: Lookup,
                       jurisdiction: str, as_of: date) -> list[tuple[str, str]]:
    """Return (section_id, problem) for each failing citation, in order; [] means valid."""
    cited = list(cited)
    if not cited:
        return [("", "no_citation")]
    problems = []
    for section_id in cited:
        problem = _problem(section_id, retrieved, lookup, jurisdiction, as_of)
        if problem:
            problems.append((section_id, problem))
    return problems


def _problem(section_id: str, retrieved: set[str], lookup: Lookup,
             jurisdiction: str, as_of: date) -> str | None:
    if section_id not in retrieved:
        return "not_retrieved"
    ref = lookup(section_id)
    if ref is None:
        return "unknown_section"
    if ref.jurisdiction != jurisdiction:
        return "wrong_jurisdiction"
    if not _in_force(ref, as_of):
        return "not_in_force"
    return None


def _in_force(ref: SectionRef, as_of: date) -> bool:
    started = ref.in_force_from is not None and ref.in_force_from <= as_of
    return started and (ref.in_force_to is None or as_of < ref.in_force_to)


def validate_numbers(text: str, labels: Iterable[str], cited_texts: Iterable[str]) -> list[tuple[str, str]]:
    """Return ("", "ungrounded_number:<n>") for each stated number no cited section contains."""
    return [("", f"ungrounded_number:{n}") for n in ungrounded_numbers(text, labels, cited_texts)]


def validate_quotes(text: str, cited: Iterable[tuple[str, str]]) -> list[tuple[str, str]]:
    """Return (section_id, "unquoted_citation") for each cited section the answer does not quote."""
    return [(section_id, "unquoted_citation") for section_id, section_text in cited
            if not quotes_section(text, section_text)]



def validate_verbatim(text: str, cited: Iterable[tuple[str, str, str]]) -> list[tuple[str, str]]:
    """Return (section_id, "nonverbatim_quote") for each quoted span not verbatim (S5a)."""
    return [(section_id, "nonverbatim_quote") for section_id in nonverbatim_quotes(text, cited)]


def content_problems(text: str, cited, computed: Iterable[str] = ()) -> list[tuple[str, str]]:
    """The D3 content checks over cited hits (objects with section_id, citation, text): each
    cited section is quoted, every quoted span is verbatim (S5a), every stated number appears in
    a cited section or a computed value (`computed`; empty from the pipeline today). Shared by the
    pipeline's gate and the model generator's check (5.23)."""
    cited = list(cited)
    labels = [label for h in cited for label in (h.citation, h.section_id)]
    return (validate_quotes(text, [(h.section_id, h.text) for h in cited])
            + validate_verbatim(text, [(h.section_id, h.citation, h.text) for h in cited])
            + validate_numbers(text, labels, [h.text for h in cited] + list(computed)))
