"""Extractive generation (DESIGN D9): quote the top retrieved provisions into a
locale template and cite exactly those section IDs. Deterministic, no model key."""
from dataclasses import dataclass, field
from datetime import date

from ..reference import display_name


@dataclass(frozen=True)
class Retrieved:
    section_id: str
    citation: str
    text: str
    score: float


@dataclass(frozen=True)
class Draft:
    text: str
    cited_ids: list[str] = field(default_factory=list)
    meta: dict = field(default_factory=dict)  # trace keys a model generator adds (DESIGN 5.23)


def extractive_answer(hits: list[Retrieved], jurisdiction: str, as_of: date,
                      locale: dict[str, str], top_k: int = 3) -> Draft:
    chosen = hits[:top_k]
    if not chosen:
        return Draft("", [])
    lines = [locale["answer.intro"].format(jurisdiction_name=display_name(jurisdiction), as_of=as_of.isoformat())]
    lines += [locale["answer.quote"].format(citation=h.citation, text=h.text) for h in chosen]
    lines.append(locale["answer.disclaimer"])
    return Draft("\n".join(lines), [h.section_id for h in chosen])
