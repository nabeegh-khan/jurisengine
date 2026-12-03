"""Slices and PASS/FAIL/SKIP lines for the harness (DESIGN 6.1)."""
from collections import defaultdict
from collections.abc import Sequence

from .calibration import calibration_lines
from .context import Context, Result, Score
from .hallucination import hallucination_lines
from .infolines import bracket
from .intervals import bootstrap, wilson
from .labels import Labels
from .gates import MIN_PROBES, citation_resolution, contamination, quote_verbatim
from .scored import (citation_accuracy, correct_outcome, coverage, error_replay, is_refusal,
                     numeric_grounding, refusal_calibration)

LOW_N = 5
EMPTY = {"contamination": "no probes", "citation_resolution": "no citations",
         "quote_verbatim": "no answers"}


def slices(results: Sequence[Result]) -> list[tuple[str, list[Result]]]:
    """overall, then jurisdiction=<code|unresolved>, then topic=<topic|none>, each sorted."""
    by_jur, by_topic = defaultdict(list), defaultdict(list)
    for r in results:
        by_jur[r.question.get("jurisdiction") or "unresolved"].append(r)
        by_topic[r.question.get("topic") or "none"].append(r)
    return ([("overall", list(results))]
            + [(f"jurisdiction={k}", by_jur[k]) for k in sorted(by_jur)]
            + [(f"topic={k}", by_topic[k]) for k in sorted(by_topic)])


def _scores(ctx: Context, part: list[Result], overall: bool) -> list[tuple[str, Score]]:
    precision, recall, reason = refusal_calibration(ctx, part)
    return [
        ("contamination", contamination(ctx, part, min_probes=MIN_PROBES if overall else 0)),
        ("citation_resolution", citation_resolution(ctx, part)),
        ("quote_verbatim", quote_verbatim(ctx, part)),
        ("citation_accuracy", citation_accuracy(ctx, part)),
        ("refusal_precision", precision), ("refusal_recall", recall),
        ("refusal_reason", reason), ("coverage", coverage(ctx, part)),
        ("error_replay", error_replay(ctx, part)),
        ("numeric_grounding", numeric_grounding(ctx, part)),
    ]


def outcome_line(ctx: Context, name: str, part: list[Result]) -> str:
    """The four outcome counts of a slice (S5c); they add up to n."""
    counts: dict[str, int] = dict.fromkeys(
        ("answered_correctly", "refused_correctly", "refused_wrongly", "answered_wrongly"), 0)
    for r in part:
        if is_refusal(r):
            counts["refused_correctly" if correct_outcome(ctx, r) else "refused_wrongly"] += 1
        elif r.response.get("status") == "answer" and correct_outcome(ctx, r):
            counts["answered_correctly"] += 1
        else:  # a wrong answer, or a status that is neither answer nor refusal (DESIGN 6.1)
            counts["answered_wrongly"] += 1
    shown = " ".join(f"{k}={v}" for k, v in counts.items())
    return f"INFO outcomes {name}: {shown} (n={len(part)})"


def _fmt(value: float | int | None) -> str:
    return str(value) if isinstance(value, int) else f"{value:.2f}"


def _resolution_groups(ctx: Context, part: list[Result]) -> list[tuple[int, int]]:
    """(resolving citations, citations) per response: citations cluster in answers."""
    return [(sum(ctx.resolves(s, r.response.get("jurisdiction"), r.as_of) for s in r.cited_ids),
             len(r.cited_ids)) for r in part if r.cited_ids]


def _line(metric: str, name: str, score: Score, overall: bool,
          interval: bool = False, groups: list[tuple[int, int]] | None = None
          ) -> tuple[str, bool]:
    """The report line and whether it fails a hard gate; with `interval`, a share gains its
    Wilson 95% interval (DESIGN 6.4)."""
    empty = score.n == 0
    if empty and not (score.hard and overall):
        return f"SKIP {metric} {name}: {EMPTY.get(metric, 'no questions')}", False
    status = "PASS" if score.passed else "FAIL"
    shown = _fmt(score.value) if score.value is not None else "none"
    line = f"{status} {metric} {name}: {shown} (threshold {_fmt(score.threshold)}, n={score.n})"
    if interval and isinstance(score.value, float):
        bounds = bootstrap(groups) if groups else wilson(round(score.value * score.n), score.n)
        line += " " + bracket(*bounds)
    if score.n < LOW_N and not score.hard:  # a rate over few questions; gates are counts
        line += " (low n)"
    return line, score.hard and not score.passed


def run_harness(ctx: Context, results: Sequence[Result],
                labels: Labels | None = None) -> tuple[list[str], bool]:
    """Without labels the output is the 6.1 report, unchanged; with labels, shares gain
    intervals and the 6.4 lines replace the groundedness SKIP (DESIGN 6.4)."""
    lines: list[str] = []
    ok = True
    for name, part in slices(results):
        overall = name == "overall"
        lines.append(outcome_line(ctx, name, part))
        scores = _scores(ctx, part, overall)
        for metric, score in scores:
            line, hard_fail = _line(metric, name, score, overall, interval=labels is not None,
                                    groups=_resolution_groups(ctx, part)
                                    if metric == "citation_resolution" else None)
            lines.append(line)
            ok = ok and not hard_fail
        if overall and labels is None:
            lines.append("SKIP groundedness overall: judge not implemented")
        elif overall:
            extra, bleed_ok = _labelled_lines(ctx, part, labels, dict(scores))
            lines += extra
            ok = ok and bleed_ok
    return lines, ok


def _labelled_lines(ctx: Context, part: list[Result], labels: Labels,
                    scores: dict[str, Score]) -> tuple[list[str], bool]:
    calibration, ok = calibration_lines(ctx, part, labels, scores["refusal_precision"],
                                        scores["refusal_recall"])
    return hallucination_lines(ctx, part, labels) + calibration, ok
