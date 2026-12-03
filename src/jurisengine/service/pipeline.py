"""POST /answer logic (DESIGN section 5): resolve (D6, 5.1), coverage (D8),
topic cell (NOT_APPLICABLE), retrieve (D1, D9), generate (D9), validate (D3).
Every step appends to the trace. Storage is reached only through `Ports`,
so the decision order is tested without a database. Step wall times go to
`Outcome.timings`, never the trace (DESIGN 5.9)."""
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date
from time import perf_counter
from typing import Protocol

from ..reference import JURISDICTIONS, display_name
from .concepts import ConceptScope
from .facts import Facts
from .generator import Draft, Retrieved, extractive_answer
from .locale import refusal_text
from .exemptions import record_exemption, stated_exemption
from .foreign_law import mentions_foreign_law, names_canadian_place, names_foreign_statute
from .named_sections import absent_sections, named_sections
from .resolver import UNRESOLVED, Resolution, period_start, resolve
from .scope_rules import NO_WORK_CLARIFY
from .term_path import (matched_topics, retrieval_query, search, term_notice, topic_and_pairs,
                        topic_step)
from .terms import TermPair
from .topics import load_fallbacks
from .validator import SectionRef, content_problems, validate_citations


KNOWN_JURISDICTIONS = frozenset(j["code"] for j in JURISDICTIONS)

@dataclass(frozen=True)
class Request:
    question: str
    person_id: str | None
    employer_id: str | None
    jurisdiction: str | None
    as_of: date
    period_from: date | None = None  # opens the period [period_from, as_of] (DESIGN 5.3)
    role: str | None = None  # from the employee record, one of RECORD_ROLES (DESIGN 5.10)
    stated_roles: bool = True  # 5.7's stated-role refusal; the page path turns it off (DESIGN 5.26)
    role_step: dict | None = None  # where the role came from, recorded first in the trace (5.26)
    answered: tuple[tuple[str, bool], ...] = ()  # clarifying facts the record states (DESIGN 5.30)


@dataclass(frozen=True)
class Instrument:
    id: str
    ingest_status: str
    scope_rule: str
    scope_citation: str
    scope_url: str
    jurisdiction: str = ""
    window_from: date | None = None  # DESIGN 5.8: consolidation start; None when not ingested
    window_to: date | None = None    # read date of the source


@dataclass
class Outcome:
    status: str
    jurisdiction: str | None
    text: str
    citations: list[dict] = field(default_factory=list)
    scope_refs: list[dict] = field(default_factory=list)
    reason_code: str | None = None
    trace: list[dict] = field(default_factory=list)
    clarify: list[dict] = field(default_factory=list)  # [{code, text}], unresolved refusals only (5.3)
    caveats: list[str] = field(default_factory=list)  # regulation caveats on answers (5.7)
    exemption_refs: list[dict] = field(default_factory=list)  # [{citation, url}], stated exemptions (5.7)
    timings: dict[str, float] = field(default_factory=dict)  # ms per step reached (5.9)


class Ports(Protocol):
    def facts(self, person_id: str, employer_id: str) -> Facts: ...
    def instruments(self, jurisdiction: str) -> list[Instrument]: ...
    def instruments_for_rules(self, codes: tuple[str, ...]) -> list[Instrument]: ...
    def classify(self, question: str) -> str | None: ...
    def topic_set(self, question: str) -> set[str]: ...  # every topic after refinement (5.5, 5.13)
    def term_pairs(self) -> tuple[TermPair, ...]: ...  # DESIGN 5.13
    def concept_scope(self, topic: str, jurisdiction: str) -> list[ConceptScope]: ...  # DESIGN 5.18
    def cell_status(self, topic: str, jurisdiction: str) -> str | None: ...
    # `needed`: content words a provision must share to support; the adapter's own default
    # (MIN_SCORE) unless a term pair sets it (DESIGN 5.13)
    def retrieve(self, question: str, jurisdiction: str, as_of: date, needed: int = ...) -> list[Retrieved]: ...
    def cell_sections(self, topic: str, jurisdiction: str, as_of: date) -> list[Retrieved]: ...
    def exists_out_of_force(self, question: str, jurisdiction: str, as_of: date, needed: int = ...) -> bool: ...
    def lookup(self, section_id: str) -> SectionRef | None: ...
    def section_hit(self, section_id: str, as_of: date) -> Retrieved | None: ...  # DESIGN 5.29


Generate = Callable[[list[Retrieved], str, date, dict], Draft]


def answer(request: Request, ports: Ports, locale: dict[str, str],
           generate: Generate | None = None) -> Outcome:
    timings: dict[str, float] = {}
    start = perf_counter()
    outcome = _decide(request, ports, locale, generate, timings, start)
    outcome.timings = {**timings, "total": _ms_since(start)}
    return outcome


def _ms_since(start: float) -> float:
    return (perf_counter() - start) * 1000


def _decide(request, ports, locale, generate, timings, start) -> Outcome:
    trace: list[dict] = [dict(request.role_step)] if request.role_step else []
    resolution = _resolve(request, ports)
    timings["resolve"] = _ms_since(start)
    tested_instruments = ports.instruments_for_rules(resolution.considered)
    trace.append({"step": "resolve", "jurisdiction": resolution.jurisdiction,
                  "considered": list(resolution.considered),
                  "clarify": list(resolution.clarify),
                  "scope": [i.scope_citation for i in tested_instruments]})
    if resolution.answered:  # only when a record's answer settled a rule, so older traces are unchanged (5.30)
        trace[-1]["answered"] = dict(resolution.answered)
    if resolution.reason == UNRESOLVED:
        refs = _scope_refs(tested_instruments)
        outcome = _refuse(UNRESOLVED, None, locale, trace, refs)
        outcome.clarify = [{"code": c, "text": locale[f"clarify.{c}"]} for c in resolution.clarify]
        return outcome
    jurisdiction = resolution.jurisdiction
    instruments = ports.instruments(jurisdiction)
    ingested = [i for i in instruments if i.ingest_status == "ingested"]
    trace.append({"step": "coverage", "instruments": [i.id for i in instruments],
                  "ingested": [i.id for i in ingested]})
    if not ingested:
        return _refuse("NOT_COVERED", jurisdiction, locale, trace, _scope_refs(instruments))
    if _outside_window(ingested, request.as_of, trace):
        return _refuse("OUTSIDE_CONSOLIDATION", jurisdiction, locale, trace)
    foreign = names_foreign_statute(request.question)
    if foreign is not None and not names_canadian_place(request.question):  # 5.19 part 3: nothing retrieved or cited
        trace.append({"step": "foreign_law", "name": foreign})
        outcome = _refuse("NOT_COVERED", jurisdiction, locale, trace)
        outcome.text = locale["foreign_law"].format(name=foreign)
        return outcome
    named = named_sections(request.question)
    absent = absent_sections(named, [i.id for i in ingested], ports.lookup, request.as_of)
    if absent:  # DESIGN 5.15: the step is traced only on this refusal, so other traces are unchanged
        trace.append({"step": "sections", "named": named, "absent": absent})
        outcome = _refuse("NO_SUPPORT", jurisdiction, locale, trace)
        outcome.text = locale["absent_section"].format(sections=", ".join(absent))
        return outcome
    tested = _scope_refs(tested_instruments)
    from .explain import answer_section, explain_query  # here: explain builds on this module
    query = explain_query(request.question)
    if query is not None:  # DESIGN 5.29: one section, answered from its own text
        return answer_section(query, request, ports, locale, generate or extractive_answer, jurisdiction,
                              [i.id for i in ingested], trace, tested, timings)
    return _answer_from_corpus(request, ports, locale, generate or extractive_answer,
                               jurisdiction, trace, tested, timings)


def _answer_from_corpus(request, ports, locale, generate, jurisdiction, trace, tested,
                        timings) -> Outcome:
    topic, pairs = topic_and_pairs(request.question, ports, jurisdiction)
    status = ports.cell_status(topic, jurisdiction) if topic else None
    step = topic_step(topic, status, pairs)
    trace.append(step)
    if topic is None:  # DESIGN 5.5: answers come only for topics with cells
        matched = matched_topics(request.question, ports, jurisdiction)
        if len(matched) > 1:  # DESIGN 5.16: the key exists only on this refusal
            step["matched"] = matched
        outcome = _refuse("NO_SUPPORT", jurisdiction, locale, trace)
        if len(matched) > 1 and all(_askable(t, jurisdiction, ports) for t in matched):
            names = ", ".join(locale[f"topic.{t}"] for t in matched)
            outcome.text = locale["several_topics"].format(topics=names)
        return outcome
    if status in (None, "needs_read"):  # DESIGN 5.18 rule 3: no read cell here, never ranking alone
        return _no_cell(topic, jurisdiction, ports, locale, trace)
    absent_line = None
    if status == "not_applicable":
        sibling = _sibling(topic, jurisdiction, ports, locale)
        if sibling is None:
            outcome = _refuse("NOT_APPLICABLE", jurisdiction, locale, trace)
            silent = locale.get(f"silent.{topic}.{jurisdiction}")
            if silent is not None:  # DESIGN 5.24: name the statute and say it is silent
                outcome.text = silent
            return outcome
        trace[-1]["fallback"] = sibling  # DESIGN 5.6: answer from the rule that does apply
        absent_line = locale[f"absent.{topic}.{jurisdiction}"]
        topic, status = sibling, "confirmed"
    exemption = stated_exemption(request.question, topic, jurisdiction) if request.stated_roles else None
    if exemption is None and request.role is not None:  # DESIGN 5.10: the record's role
        exemption = record_exemption(request.role, topic, jurisdiction)
    if exemption is not None:  # DESIGN 5.7: an excluded role, stated or on the record
        trace.append({"step": "exemption_check", "ref": exemption["citation"]})
        outcome = _refuse("NOT_APPLICABLE", jurisdiction, locale, trace)
        outcome.text = locale[f"exemption.{topic}.{jurisdiction}"]
        outcome.exemption_refs = [dict(exemption)]
        return outcome
    query, needed = retrieval_query(request.question, pairs)
    began = perf_counter()
    found = search(ports.retrieve, query, jurisdiction, request.as_of, needed)
    # The pin orders a supported answer; it is not support itself (DESIGN 5.5).
    pinned = ports.cell_sections(topic, jurisdiction, request.as_of) if status == "confirmed" and found else []
    timings["retrieve"] = _ms_since(began)
    pinned_ids = {p.section_id for p in pinned}
    hits = pinned + [h for h in found if h.section_id not in pinned_ids]
    trace.append({"step": "retrieve", **({"query": query} if pairs else {}),
                  "pinned": [p.section_id for p in pinned],
                  "hits": [{"section_id": h.section_id, "score": h.score} for h in found],
                  **_retrieval_note(ports)})
    if not hits:
        out_of_force = search(ports.exists_out_of_force, query, jurisdiction, request.as_of, needed)
        reason = "NOT_IN_FORCE" if out_of_force else "NO_SUPPORT"
        return _refuse(reason, jurisdiction, locale, trace)
    outcome = generate_and_validate(request, ports, locale, generate, jurisdiction, trace, tested, timings,
                                    hits, absent_line)
    if outcome.status != "answer":
        return outcome
    # keyed on the topic the answer is drawn from (5.7); kept out of the validated text (D3)
    outcome.caveats = term_notice(locale, pairs) + _caveats(locale, topic, jurisdiction)
    mention = mentions_foreign_law(request.question) or names_foreign_statute(request.question)
    if mention is not None:  # DESIGN 5.19 part 3: a foreign place with a law word gets a notice
        trace.append({"step": "foreign_mention", "phrase": mention})
        outcome.caveats.append(locale["notice.foreign_law"].format(jurisdiction_name=display_name(jurisdiction)))
    return outcome


def generate_and_validate(request, ports, locale, generate, jurisdiction, trace, tested, timings, hits,
                          absent_line=None) -> Outcome:
    """Draft from the hits, then D3: an answer citing only hits, grounded and in force, else
    CITATION_INVALID. Shared by the topic path and the section-explanation path (DESIGN 5.29)."""
    draft = generate(hits, jurisdiction, request.as_of, locale)
    if absent_line and draft.cited_ids:
        draft = Draft(f"{absent_line}\n{draft.text}", draft.cited_ids, draft.meta)
    trace.append({"step": "generate", "generator": getattr(generate, "__name__", "unnamed"),
                  "cited": list(draft.cited_ids), **draft.meta})  # meta: model generator only (5.23)
    began = perf_counter()
    problems = validate_citations(draft.cited_ids, {h.section_id for h in hits}, ports.lookup,
                                  jurisdiction, request.as_of)
    by_id = {h.section_id: h for h in hits}
    if not problems:  # every cited ID is now a hit, so its text is at hand (D3, review #38 B6)
        problems = _ungrounded(draft, by_id)
    timings["validate"] = _ms_since(began)
    trace.append({"step": "validate", "problems": [list(p) for p in problems]})
    if problems:
        return _refuse("CITATION_INVALID", jurisdiction, locale, trace)
    citations = [{"section_id": i, "citation": by_id[i].citation} for i in draft.cited_ids]
    return Outcome("answer", jurisdiction, draft.text, citations, tested, None, trace)


def _askable(topic: str, jurisdiction: str, ports: Ports) -> bool:
    """DESIGN 5.16: asked alone here, the topic gets an answer or a named refusal (a read cell, or
    a concept row naming its instrument), so 'ask one at a time' is true for it."""
    status = ports.cell_status(topic, jurisdiction)
    return status in ("confirmed", "not_applicable") or bool(ports.concept_scope(topic, jurisdiction))


def _no_cell(topic: str, jurisdiction: str, ports: Ports, locale: dict[str, str],
             trace: list[dict]) -> Outcome:
    """DESIGN 5.18 rule 3: NOT_COVERED naming the governing instrument when a concept row exists
    for this topic and jurisdiction, NO_SUPPORT otherwise; nothing is retrieved either way. The
    instrument goes in scope_refs, never in citations."""
    rows = ports.concept_scope(topic, jurisdiction)
    if not rows:
        return _refuse("NO_SUPPORT", jurisdiction, locale, trace)
    trace.append({"step": "concept_scope", "topic": topic, "citations": [r.citation for r in rows]})
    refs = [{"topic": topic, "citation": r.citation, "url": r.url} for r in rows]
    outcome = _refuse("NOT_COVERED", jurisdiction, locale, trace, refs)
    outcome.text = locale["not_covered.concept"].format(
        topic=locale[f"topic.{topic}"], instruments="; ".join(r.citation for r in rows))
    return outcome


def _retrieval_note(ports) -> dict:
    """DESIGN 5.33: only a hybrid-wrapped adapter has a note; keyword-only traces are unchanged."""
    note = getattr(ports, "retrieval_note", None)
    return {"retrieval": note()} if note is not None else {}


def _caveats(locale: dict[str, str], topic: str, jurisdiction: str) -> list[str]:
    key = f"caveat.{topic}.{jurisdiction}"
    return [locale[key]] if key in locale else []


def _ungrounded(draft, by_id: dict) -> list[tuple[str, str]]:
    """Content checks (DESIGN D3): each cited section is quoted, every quoted span is
    verbatim (S5a), and every stated number appears in a cited section."""
    return content_problems(draft.text, [by_id[i] for i in draft.cited_ids])


def _outside_window(ingested: list[Instrument], as_of: date, trace: list[dict]) -> bool:
    """DESIGN 5.8: outside [consolidation start, read date] of every ingested instrument."""
    windows = [(i.window_from, i.window_to) for i in ingested if i.window_from and i.window_to]
    if not windows:
        return False
    trace.append({"step": "window", "from": min(w[0] for w in windows).isoformat(),
                  "to": max(w[1] for w in windows).isoformat(),
                  "windows": [f"{a.isoformat()}/{b.isoformat()}" for a, b in windows]})
    return not any(start <= as_of <= end for start, end in windows)


def _sibling(topic: str, jurisdiction: str, ports: Ports, locale: dict[str, str]) -> str | None:
    """The sibling topic when its cell is confirmed and the absent line exists, else None."""
    sibling = load_fallbacks().get(topic)
    if sibling is None or ports.cell_status(sibling, jurisdiction) != "confirmed":
        return None
    return sibling if f"absent.{topic}.{jurisdiction}" in locale else None


def _resolve(request: Request, ports: Ports) -> Resolution:
    period_start(request.as_of, request.period_from)  # validated on every path, override included
    has_facts = bool(request.person_id or request.employer_id)
    if request.jurisdiction and has_facts:
        raise ValueError("give employment facts or a jurisdiction override, not both")
    if request.jurisdiction:
        if request.jurisdiction not in KNOWN_JURISDICTIONS:  # all 14 (DESIGN 3.1)
            raise ValueError(f"unknown jurisdiction: {request.jurisdiction}")
        return Resolution(request.jurisdiction, None, ())
    if has_facts:
        if not (request.person_id and request.employer_id):
            raise ValueError("person and employer must be given together")
        facts = ports.facts(request.person_id, request.employer_id)
        if not facts.employments:
            raise ValueError(f"no employment records for {request.person_id} with {request.employer_id}")
        return resolve(facts, request.as_of, request.period_from, request.answered)
    # no facts and no override: nothing says where the work is (DESIGN 5.10, typed location)
    return Resolution(None, UNRESOLVED, (), (NO_WORK_CLARIFY,))


def _scope_refs(instruments: list[Instrument]) -> list[dict]:
    return [{"instrument_id": i.id, "citation": i.scope_citation, "url": i.scope_url}
            for i in instruments]


def _refuse(reason: str, jurisdiction: str | None, locale: dict[str, str],
            trace: list[dict], scope_refs: list[dict] | None = None) -> Outcome:
    trace.append({"step": "refuse", "reason_code": reason})
    return Outcome("refusal", jurisdiction, refusal_text(locale, reason), [],
                   scope_refs or [], reason, trace)
