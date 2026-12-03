"""Claim labels, hallucination rates and rule-based citation quality (DESIGN 6.4).

Claim labels, first match wins: (1) contradicted by rule; (2) the judge's label from
judge_label.csv; (3) supported when the claim cites an accepted section (or a
descendant), else unjudged. The lead line is checked by rule only and never takes a
judge label (a judge row for it is an input error, label_checks.py): its jurisdiction
and date are both rule-checkable, so a lead line that no rule contradicts is supported."""
from collections import defaultdict
from collections.abc import Sequence
from datetime import date

from ..checks.common import in_force_on
from ..grounding import ungrounded_numbers
from ..reference import display_name
from .claims import Claim, split_claims
from .context import Context, Result
from .infolines import bracket, grouped, share
from .intervals import bootstrap, wilson
from .labels import Labels
from .scored import _matches

HALLUCINATED = {"strict": {"contradicted"},
                "standard_low": {"neutral", "contradicted"},  # unjudged counted supported
                "standard_high": {"neutral", "contradicted", "unjudged"}}  # ... counted neutral


def contradiction(ctx: Context, r: Result, claim: Claim, as_of: date) -> str | None:
    """The first rule the claim breaks, or None. Rules never ask a model."""
    expected = r.question.get("jurisdiction")
    if claim.kind == "lead":
        if expected is None or claim.jurisdiction not in (expected, display_name(expected)):  # code or name, 5.34
            return "lead_jurisdiction"
        return "lead_date" if claim.as_of != as_of.isoformat() else None
    section = ctx.sections.get(claim.section_id)
    if section is None:
        return "section_missing"
    if section["jurisdiction"] != expected:
        return "other_jurisdiction"
    if not in_force_on(section, as_of):
        return "not_in_force"
    text = section.get("text", "")
    if ungrounded_numbers(claim.span, [claim.label, claim.section_id], [text]):
        return "number_not_in_cited_text"
    return "not_verbatim" if claim.span not in " ".join(text.split()) else None


def label_claims(ctx: Context, r: Result, labels: Labels) -> list[str]:
    item = labels.items.get(r.question["id"])
    as_of = item.as_of if item and item.as_of else r.as_of
    accepted = item.accepted if item else frozenset()
    out = []
    for claim in split_claims(r.response):
        judged = labels.judge.get((r.question["id"], claim.index))
        if contradiction(ctx, r, claim, as_of):
            out.append("contradicted")
        elif claim.kind == "lead":
            out.append("supported")
        elif judged:
            out.append(judged)
        elif any(_matches(claim.section_id, a) for a in accepted):
            out.append("supported")
        else:
            out.append("unjudged")
    return out


def _count(labels: Sequence[str], mode: str) -> int:
    return sum(label in HALLUCINATED[mode] for label in labels)


def claim_level(per_answer: Sequence[Sequence[str]], mode: str) -> tuple[int, int]:
    return sum(_count(a, mode) for a in per_answer), sum(len(a) for a in per_answer)


def answer_level(per_answer: Sequence[Sequence[str]], mode: str) -> tuple[int, int]:
    return sum(_count(a, mode) > 0 for a in per_answer), len(per_answer)


def severity(per_answer: Sequence[Sequence[str]], mode: str) -> dict[str, int]:
    buckets = dict.fromkeys(("0", "1", "2", "3+"), 0)
    for a in per_answer:
        k = _count(a, mode)
        buckets["3+" if k >= 3 else str(k)] += 1
    return buckets


def _answers(results: Sequence[Result]) -> list[Result]:
    return [r for r in results if r.response.get("status") == "answer"]


def citation_quality(results: Sequence[Result], labels: Labels) -> tuple[tuple[int, int],
                                                                         tuple[int, int]]:
    """Recall: answers citing an accepted section, over answers with accepted sections.
    Precision: citations that are accepted sections or descendants, over those answers' citations."""
    groups = _precision_groups(results, labels)
    recall = (sum(k > 0 for k, _ in groups), len(groups))
    return recall, (sum(k for k, _ in groups), sum(n for _, n in groups))


def _precision_groups(results: Sequence[Result], labels: Labels) -> list[tuple[int, int]]:
    groups = []
    for r in _answers(results):
        item = labels.items.get(r.question["id"])
        if item and item.accepted:
            hits = sum(any(_matches(c, a) for a in item.accepted) for c in r.cited_ids)
            groups.append((hits, len(r.cited_ids)))
    return groups


def hallucination_lines(ctx: Context, results: Sequence[Result], labels: Labels) -> list[str]:
    """INFO lines overall and per category; the gate is not hard until the judge lands."""
    by_slice: dict[str, list[list[str]]] = defaultdict(list)
    for r in _answers(results):
        item = labels.items.get(r.question["id"])
        claims = label_claims(ctx, r, labels)
        by_slice["overall"].append(claims)
        by_slice[f"category={item.category if item else 'unlabelled'}"].append(claims)
    if not by_slice:
        return ["SKIP hallucination overall: no answers"]
    lines = []
    for name in ["overall"] + sorted(k for k in by_slice if k != "overall"):
        lines += _slice_lines(name, by_slice[name])
    recall, _ = citation_quality(results, labels)
    lines.append(share("citation_recall", "overall", *recall,
                       empty="no answers with accepted sections"))
    lines.append(grouped("citation_precision", "overall", _precision_groups(results, labels),
                         empty="no answers with accepted sections"))
    return lines


def _slice_lines(name: str, per_answer: list[list[str]]) -> list[str]:
    unjudged = sum(a.count("unjudged") for a in per_answer)
    claim_groups = {m: [(_count(a, m), len(a)) for a in per_answer] for m in HALLUCINATED}
    lines = [grouped("hallucination_claim_strict", name, claim_groups["strict"], "no claims"),
             _range_line("hallucination_claim_standard", name, unjudged,
                         *(claim_level(per_answer, m) for m in ("standard_low", "standard_high")),
                         bounds=lambda m: bootstrap(claim_groups[m]) if any(
                             n for _, n in claim_groups[m]) else (0.0, 0.0)),
             share("hallucination_answer_strict", name, *answer_level(per_answer, "strict")),
             _range_line("hallucination_answer_standard", name, unjudged,
                         *(answer_level(per_answer, m) for m in ("standard_low", "standard_high")),
                         bounds=lambda m: wilson(*answer_level(per_answer, m)))]
    modes = ("standard_low", "standard_high") if unjudged else ("standard_low",)
    for mode in modes:
        n = len(per_answer)  # each bucket's share of answers, with its Wilson interval
        shown = " ".join(f"{k}={v} {bracket(*wilson(v, n))}"
                         for k, v in severity(per_answer, mode).items())
        note = "unjudged as neutral" if mode == "standard_high" else "unjudged as supported"
        lines.append(f"INFO hallucination_severity {name}: {shown} (standard, {note}, "
                     f"n={len(per_answer)})")
    return lines


def _range_line(metric: str, name: str, unjudged: int, low: tuple[int, int],
                high: tuple[int, int], bounds) -> str:
    """One value when nothing is unjudged; otherwise the range, never one number."""
    n = low[1]
    if n == 0:
        return f"SKIP {metric} {name}: no claims"
    lo, hi = bounds("standard_low")[0], bounds("standard_high")[1]
    if not unjudged:
        return f"INFO {metric} {name}: {low[0] / n:.2f} (n={n}) {bracket(lo, hi)}"
    return (f"INFO {metric} {name}: {low[0] / n:.2f}-{high[0] / n:.2f} "
            f"(n={n}, unjudged_claims={unjudged}) {bracket(lo, hi)}")
