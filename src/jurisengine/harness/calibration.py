"""Coverage and selective risk, grounded-refusal F1, false premise, error replay detection
and jurisdiction bleed (DESIGN 6.4)."""
from collections import defaultdict
from collections.abc import Sequence
from datetime import date

from .context import Context, Result, Score
from .infolines import bracket, share
from .intervals import bootstrap_stat, wilson
from .labels import Labels
from .scored import correct_outcome, error_replay, is_refusal

FALSE_PREMISE = "FALSE_PREMISE"


def _answered(r: Result) -> bool:
    return r.response.get("status") == "answer"


def coverage_risk(ctx: Context, results: Sequence[Result]) -> tuple[tuple[int, int],
                                                                    tuple[int, int]]:
    """(answered, all) and (answered with a wrong outcome, answered); always a pair."""
    answered = [r for r in results if _answered(r)]
    wrong = sum(not correct_outcome(ctx, r) for r in answered)
    return (len(answered), len(results)), (wrong, len(answered))


def f1(precision: float | None, recall: float | None) -> float | None:
    if precision is None or recall is None:
        return None
    return 0.0 if precision + recall == 0 else 2 * precision * recall / (precision + recall)


def _flagged(r: Result) -> bool:
    """A premise flag: a FALSE_PREMISE refusal, or an answer marked premise "corrected"."""
    if is_refusal(r):
        return r.response.get("reason_code") == FALSE_PREMISE
    return _answered(r) and r.response.get("premise") == "corrected"


def false_premise(results: Sequence[Result], labels: Labels) -> dict[str, tuple[int, int]]:
    """Precision is over every flag in the run: a flag on a question with no premise row
    is a false positive. Recall and true-premise identification are over premise rows."""
    labelled = [(r, labels.premises[r.question["id"]]) for r in results
                if r.question["id"] in labels.premises]
    flagged = [r for r in results if _flagged(r)]
    false = [r for r, p in labelled if p.false]
    true = [r for r, p in labelled if not p.false]

    def is_false(r: Result) -> bool:
        premise = labels.premises.get(r.question["id"])
        return premise is not None and premise.false

    return {"precision": (sum(is_false(r) for r in flagged), len(flagged)),
            "recall": (sum(_flagged(r) for r in false), len(false)),
            "true_premise": (sum(_answered(r) and not _flagged(r) for r in true), len(true))}


def replay_detection(ctx: Context, labels: Labels) -> tuple[int, int]:
    """Logged wrong responses the harness marks wrong, over logged wrong responses."""
    lines = labels.replay_wrong or []
    detected = 0
    for line in lines:
        question = ctx.questions[line["question_id"]]  # known: label_checks runs first
        # correct_outcome does not read as_of; date.min only fills the field
        replay = Result(question, line["response"], line.get("as_of") or date.min)
        detected += not correct_outcome(ctx, replay)
    return detected, len(lines)


def _fact_resolved(question: dict) -> bool:
    """Person and employer set: the record resolves the jurisdiction. A question without
    them is sent with a jurisdiction override, where bleed is tautological (DESIGN 6.4)."""
    return bool(question.get("person_id")) and bool(question.get("employer_id"))


def jurisdiction_bleed(ctx: Context, results: Sequence[Result]
                       ) -> tuple[int, int, dict[str, tuple[int, int]]]:
    """Answers to fact-resolved probes citing a section outside the expected jurisdiction."""
    bled = n = 0
    by_pair: dict[str, list[int]] = defaultdict(lambda: [0, 0])
    for r in results:
        if not (_fact_resolved(r.question) and _answered(r)):
            continue
        bad = any(ctx.jurisdiction_of(s) != r.question.get("jurisdiction") for s in r.cited_ids)
        bled, n = bled + bad, n + 1
        if r.question.get("probe_pair"):
            by_pair[r.question["probe_pair"]][0] += bad
            by_pair[r.question["probe_pair"]][1] += 1
    return bled, n, {k: (v[0], v[1]) for k, v in sorted(by_pair.items())}


def calibration_lines(ctx: Context, results: Sequence[Result], labels: Labels,
                      precision: Score, recall: Score) -> tuple[list[str], bool]:
    """The 6.4 calibration lines for the overall slice, and whether the bleed gate holds."""
    lines = [_selective_risk_line(ctx, results), _f1_line(results, precision, recall)]
    premise = false_premise(results, labels)
    for metric, key, empty in (("false_premise_precision", "precision", "no premise flags"),
                               ("false_premise_recall", "recall", "no false-premise items"),
                               ("true_premise_identification", "true_premise",
                                "no true-premise items")):
        lines.append(share(metric, "overall", *premise[key], empty=empty))
    if labels.replay_wrong is None:
        lines.append("SKIP error_replay_detection overall: no replay file")
    else:
        lines.append(share("error_replay_detection", "overall", *replay_detection(ctx, labels),
                           empty="no replay lines"))
    today = error_replay(ctx, results)
    lines.append(share("error_replay_nonrecurrence", "overall",
                       round((today.value or 0) * today.n), today.n, empty="no error cases"))
    bleed, ok = _bleed_lines(ctx, results)
    return lines + bleed, ok


def _selective_risk_line(ctx: Context, results: Sequence[Result]) -> str:
    (answered, n), (wrong, _) = coverage_risk(ctx, results)
    if n == 0:
        return "SKIP selective_risk overall: no questions"
    risk = (f"{wrong / answered:.2f} {bracket(*wilson(wrong, answered))}" if answered
            else "none")
    # named apart from the 6.1 coverage line, which is a different share (tier 1, correct)
    return (f"INFO selective_risk overall: answered={answered}/{n} {answered / n:.2f} "
            f"{bracket(*wilson(answered, n))} risk={risk} (n={n})")


def _refusal_f1(sample: Sequence[Result]) -> float | None:
    refused = [r for r in sample if is_refusal(r)]
    expected = [r for r in sample if r.question["expected"] != "answer"]
    if not refused or not expected:
        return None
    precision = sum(r.question["expected"] != "answer" for r in refused) / len(refused)
    return f1(precision, sum(is_refusal(r) for r in expected) / len(expected))


def _f1_line(results: Sequence[Result], precision: Score, recall: Score) -> str:
    """F1 with a percentile bootstrap over questions (DESIGN 6.4, intervals.bootstrap_stat)."""
    value = f1(precision.value, recall.value)
    if value is None:
        return "SKIP refusal_f1 overall: no refusals"
    bounds = bootstrap_stat(list(results), _refusal_f1, len(results))
    shown = f" {bracket(*bounds)}" if bounds else ""
    return (f"INFO refusal_f1 overall: {value:.2f} (precision n={precision.n}, "
            f"recall n={recall.n}){shown}")


def _bleed_lines(ctx: Context, results: Sequence[Result]) -> tuple[list[str], bool]:
    bled, n, by_pair = jurisdiction_bleed(ctx, results)
    if n == 0:
        return ["SKIP jurisdiction_bleed overall: no fact-resolved probe answers"], True
    status = "PASS" if bled == 0 else "FAIL"
    lines = [f"{status} jurisdiction_bleed overall: {bled} (threshold 0, n={n}) "
             f"{bracket(*wilson(bled, n))}"]
    lines += [f"INFO jurisdiction_bleed probe_pair={pair}: {k} (n={m}) {bracket(*wilson(k, m))}"
              for pair, (k, m) in by_pair.items()]
    return lines, bled == 0
