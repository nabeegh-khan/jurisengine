"""The text of each section an answer cites, for arithmetic shown outside the validated answer
(DESIGN 5.9 beat 1, 5.10). Runs after the timed answer, so it never counts in the timings."""
from datetime import date

from ..service.pipeline import Outcome


def cited_texts(ports, question: str, as_of: date, outcome: Outcome) -> list[tuple[str, str]]:
    """(citation, text) of each cited section, from the cell's pins and the retrieved hits."""
    if outcome.status != "answer":
        return []
    # the topic the answer was drawn from, as the trace records it (the 5.6 fallback included)
    step = next((s for s in outcome.trace if s.get("step") == "topic"), {})
    topic = step.get("fallback") or step.get("topic")
    hits = list(ports.cell_sections(topic, outcome.jurisdiction, as_of)) if topic else []
    hits += ports.retrieve(question, outcome.jurisdiction, as_of)
    text = {h.section_id: h.text for h in reversed(hits)}
    return [(c["citation"], text.get(c["section_id"], "")) for c in outcome.citations]


def provision_texts(ports, as_of: date, outcome: Outcome) -> list[tuple[str, str]]:
    """(citation, text) of each cited provision with its descendants' text (DESIGN 5.10): a
    provision's paragraphs are their own rows, so CLC s. 169(1)'s weekly hours are in (a)."""
    if outcome.status != "answer":
        return []
    return [(c["citation"], ports.provision_text(c["section_id"], as_of)) for c in outcome.citations]
