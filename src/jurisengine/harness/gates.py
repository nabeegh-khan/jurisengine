"""Hard gates (DESIGN 6.1): contamination, citation resolution and quote verbatim."""
from collections.abc import Sequence

from ..grounding import nonverbatim_quotes

from .context import Context, Result, Score

MIN_PROBES = 10


def is_probe(question: dict) -> bool:
    remote = bool(question.get("person_id")) and bool(question.get("employer_id"))
    return bool(question.get("probe_pair")) or remote


def contamination(ctx: Context, results: Sequence[Result], min_probes: int = MIN_PROBES) -> Score:
    """Citations from a jurisdiction other than the expected one, over probe questions."""
    probes = [r for r in results if is_probe(r.question)]
    bad = sum(1 for r in probes for sid in r.cited_ids
              if ctx.jurisdiction_of(sid) != r.question["jurisdiction"]
              or r.question["jurisdiction"] is None)
    passed = bad == 0 and len(probes) >= min_probes
    return Score(bad, len(probes), threshold=0, hard=True, passed=passed)


def citation_resolution(ctx: Context, results: Sequence[Result]) -> Score:
    """Share of emitted citations that resolve in the response's jurisdiction (D3)."""
    checks = [ctx.resolves(sid, r.response.get("jurisdiction"), r.as_of)
              for r in results for sid in r.cited_ids]
    if not checks:
        return Score(None, 0, threshold=1.0, hard=True, passed=False)
    value = sum(checks) / len(checks)
    return Score(value, len(checks), threshold=1.0, hard=True, passed=value == 1.0)


def quote_verbatim(ctx: Context, results: Sequence[Result]) -> Score:
    """Quoted spans that are not verbatim in their cited section, over answers (S5a)."""
    answers = [r for r in results if r.response.get("status") == "answer"]
    bad = sum(len(nonverbatim_quotes(r.response.get("text") or "",
                                     [(c["section_id"], c.get("citation") or "",
                                       (ctx.sections.get(c["section_id"]) or {}).get("text", ""))
                                      for c in r.response.get("citations") or []]))
              for r in answers)
    return Score(bad, len(answers), threshold=0, hard=True, passed=bad == 0)
