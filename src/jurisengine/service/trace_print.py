"""Plain-text printout of one answer and its trace, for the inspection CLI (DESIGN section 5)."""
from .pipeline import Outcome


def format_outcome(outcome: Outcome) -> str:
    lines = [f"status: {outcome.status}  jurisdiction: {outcome.jurisdiction or '-'}  "
             f"reason: {outcome.reason_code or '-'}"]
    for step in outcome.trace:
        details = " ".join(f"{k}={v}" for k, v in step.items() if k not in ("step", "terms"))
        lines.append(f"  {step['step']}: {details}".rstrip())
        lines += [f"  {line}" for line in term_lines(step)]
    lines += [f"  cite: {c['citation']} [{c['section_id']}]" for c in outcome.citations]
    lines += [f"  scope: {r['citation']} <{r['url']}>" for r in outcome.scope_refs]
    lines += [f"  clarify: {c['code']}: {c['text']}" for c in outcome.clarify]
    lines += [f"  caveat: {c}" for c in outcome.caveats]
    lines += [f"  exemption: {r['citation']} <{r['url']}>" for r in outcome.exemption_refs]
    lines.append(outcome.text)
    return "\n".join(lines)


def term_lines(step: dict) -> list[str]:
    """One line per term pair a topic step matched (DESIGN 5.13); none for any other step.
    Pairs of two or more topics leave the question with no topic (5.5), and the line says so."""
    target = f"topic {step['topic']}" if step.get("topic") else "no single topic"
    return [f'term: "{t["term"]}" = "{t["term_en"]}" ({t["source_citation"]}) -> {target}'
            for t in step.get("terms", [])]
