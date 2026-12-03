"""Scored metrics (DESIGN 6.1). Thresholds are the builder's proposal pending confirmation."""
from collections.abc import Callable, Sequence

from ..grounding import ungrounded_numbers
from .context import Context, Result, Score

THRESHOLDS = {
    "citation_accuracy": 0.80, "refusal_precision": 0.90, "refusal_recall": 0.90,
    "refusal_reason": 0.90, "coverage": 0.90, "error_replay": 1.00, "numeric_grounding": 0.95,
}


def _share(name: str, outcomes: Sequence[bool]) -> Score:
    threshold = THRESHOLDS[name]
    if not outcomes:
        return Score(None, 0, threshold=threshold)
    value = sum(outcomes) / len(outcomes)
    return Score(value, len(outcomes), threshold=threshold, passed=value >= threshold)


def _over(results: Sequence[Result], keep: Callable[[Result], bool]) -> list[Result]:
    return [r for r in results if keep(r)]


def _expects_answer(r: Result) -> bool:
    return r.question["expected"] == "answer"


def is_refusal(r: Result) -> bool:
    return r.response.get("status") == "refusal"


def _matches(cited: str, expected: str) -> bool:
    """Equal, or a descendant: `s57(c)` matches `s57`; `s22.1` does not match `s22`."""
    return cited == expected or cited.startswith(expected + "(")


def citation_accuracy(ctx: Context, results: Sequence[Result]) -> Score:
    answers = _over(results, _expects_answer)
    return _share("citation_accuracy",
                  [any(_matches(c, e) for c in r.cited_ids
                       for e in ctx.expected.get(r.question["id"], set()))
                   for r in answers])


def refusal_calibration(ctx: Context, results: Sequence[Result]) -> tuple[Score, Score, Score]:
    refused = _over(results, is_refusal)
    expected = _over(results, lambda r: not _expects_answer(r))
    correct = [r for r in refused if not _expects_answer(r)]
    return (
        _share("refusal_precision", [not _expects_answer(r) for r in refused]),
        _share("refusal_recall", [is_refusal(r) for r in expected]),
        _share("refusal_reason", [r.response.get("reason_code") == r.question["expected_reason"]
                                  for r in correct]),
    )


def _covered(ctx: Context, r: Result) -> bool:
    if _expects_answer(r):
        return not is_refusal(r) and any(
            ctx.resolves(s, r.response.get("jurisdiction"), r.as_of) for s in r.cited_ids)
    return is_refusal(r) and r.response.get("reason_code") == r.question["expected_reason"]


def coverage(ctx: Context, results: Sequence[Result]) -> Score:
    tier_one = _over(results, lambda r: r.question.get("tier") == 1)
    return _share("coverage", [_covered(ctx, r) for r in tier_one])


def correct_outcome(ctx: Context, r: Result) -> bool:
    """Expected status and reason; for an expected answer, an expected section cited."""
    if not _expects_answer(r):
        return is_refusal(r) and r.response.get("reason_code") == r.question["expected_reason"]
    expected = ctx.expected.get(r.question["id"], set())
    return not is_refusal(r) and any(_matches(c, e) for c in r.cited_ids for e in expected)


def error_replay(ctx: Context, results: Sequence[Result]) -> Score:
    """Share of logged errors whose question now has the correct outcome (DESIGN 6.1)."""
    return _share("error_replay", [correct_outcome(ctx, r) for r in results
                                   for _ in ctx.errors.get(r.question["id"], [])])


def _grounded(ctx: Context, r: Result) -> bool:
    """The validator's rule (jurisengine.grounding), applied to a served answer."""
    labels = [label for c in r.response.get("citations") or []
              for label in (c.get("citation"), c.get("section_id"))]
    cited = [(ctx.sections.get(s) or {}).get("text", "") for s in r.cited_ids]
    return not ungrounded_numbers(r.response.get("text") or "", labels, cited)


def numeric_grounding(ctx: Context, results: Sequence[Result]) -> Score:
    answers = _over(results, lambda r: not is_refusal(r))
    return _share("numeric_grounding", [_grounded(ctx, r) for r in answers])
