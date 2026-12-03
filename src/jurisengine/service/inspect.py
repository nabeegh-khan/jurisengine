"""The inspection view of one stored answer (DESIGN 5.11, deliverable D4): five blocks in a fixed
order, read only from the stored request and the outcome's trace. Nothing is re-run."""
from .pipeline import Outcome, Request
from .trace_print import term_lines


def _step(outcome: Outcome, name: str) -> dict:
    return next((s for s in outcome.trace if s.get("step") == name), {})


def _jurisdiction(outcome: Outcome) -> list[str]:
    """The trace keeps the rules considered and the scope sections tested as two lists, with no
    pairing between them, so they are printed as two lists and never paired here."""
    resolve = _step(outcome, "resolve")
    lines = [f"jurisdiction: {resolve.get('jurisdiction') or 'unresolved'}",
             f"    scope rules considered: {', '.join(resolve.get('considered') or []) or '-'}",
             f"    scope sections tested (not paired with the rules): {'; '.join(resolve.get('scope') or []) or '-'}"]
    if resolve.get("clarify"):
        lines.append(f"    facts asked for: {', '.join(resolve['clarify'])}")
    return lines


def _filter(request: Request, outcome: Outcome) -> list[str]:
    """What the adapters' retrieval filters on (D1): jurisdiction and in force on the as-of date.
    The consolidation window is a gate on the as-of date before retrieval (5.8), not a filter."""
    jurisdiction = _step(outcome, "resolve").get("jurisdiction")
    if not jurisdiction or not _step(outcome, "retrieve"):
        lines = ["filter: none (no retrieval for this question)"]
    else:
        lines = [f"filter: jurisdiction={jurisdiction}, in force on {request.as_of.isoformat()}"]
    # the window step is recorded before the gate is checked, so inside or outside is read from
    # the outcome; the windows listed are the per-instrument ones the step records (5.8)
    window = _step(outcome, "window")
    if window:
        windows = ", ".join(window.get("windows", []))
        day = request.as_of.isoformat()
        if outcome.reason_code == "OUTSIDE_CONSOLIDATION":
            lines.append(f"window: as-of {day} outside every consolidation window ({windows}); "
                         "refused before retrieval, 5.8")
        else:
            lines.append(f"window: as-of {day} inside a consolidation window ({windows}); "
                         "checked before retrieval, 5.8")
    return lines


def _retrieved(outcome: Outcome) -> list[str]:
    step = _step(outcome, "retrieve")
    pinned = step.get("pinned", [])
    scores = {h["section_id"]: h["score"] for h in step.get("hits", [])}
    if not pinned and not scores:
        return ["retrieved: none"]
    lines = ["retrieved:"]
    for section_id in pinned:
        score = f" score={scores[section_id]}" if section_id in scores else ""
        lines.append(f"    {section_id} pinned{score}")
    lines += [f"    {h['section_id']} score={h['score']}" for h in step.get("hits", [])
              if h["section_id"] not in pinned]
    return lines


def _citations(outcome: Outcome) -> list[str]:
    generated = _step(outcome, "generate")
    if not generated:
        return ["citations: none (refused before generation)"]
    problems: dict[str, list[str]] = {}
    for section_id, problem in _step(outcome, "validate").get("problems", []):
        problems.setdefault(section_id, []).append(problem)
    lines = ["citations:"]
    lines += [f"    {section_id} : {', '.join(problems.get(section_id, [])) or 'ok'}"
              for section_id in generated.get("cited", [])]
    cited = set(generated.get("cited", []))
    lines += [f"    {section_id or '(whole answer)'} : {', '.join(found)}"
              for section_id, found in problems.items() if section_id not in cited]
    return lines


def _outcome(outcome: Outcome) -> list[str]:
    if outcome.status == "answer":
        return ["outcome: answer"] + [f"    caveat: {c}" for c in outcome.caveats]
    lines = [f"outcome: refusal {outcome.reason_code}", f"    {outcome.text}"]  # as stored and served
    lines += [f"    exemption: {r['citation']} <{r['url']}>" for r in outcome.exemption_refs]
    return lines


def format_inspection(request: Request, outcome: Outcome) -> str:
    # a term-pair question (5.13) adds its term line before the retrieved block; others add nothing
    return "\n".join(_jurisdiction(outcome) + _filter(request, outcome) + term_lines(_step(outcome, "topic"))
                     + _retrieved(outcome) + _citations(outcome) + _outcome(outcome))
