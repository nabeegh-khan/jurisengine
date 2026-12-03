"""Labels checked against the questions and the run (DESIGN 6.4). Run before any report
line: every problem is a LabelError naming the labels file and line."""
from collections.abc import Sequence
from pathlib import Path

from .claims import split_claims
from .context import Context, Result
from .labels import LabelError, Labels


def check_labels(ctx: Context, labels: Labels, results: Sequence[Result]) -> None:
    d = labels.directory or Path(".")
    for item in labels.items.values():
        _known(ctx, d / "item.csv", item.line, item.question_id)
        for section_id in sorted(item.accepted - set(ctx.sections)):
            raise LabelError(f"{d / 'item.csv'} line {item.line}: accepted section "
                             f"{section_id} is not in the corpus")
    for premise in labels.premises.values():
        _known(ctx, d / "premise.csv", premise.line, premise.question_id)
        _twin(labels, d / "premise.csv", premise)
    for line in labels.replay_wrong or []:
        _known(ctx, d / "replay_wrong.jsonl", line.get("line", 0), line["question_id"])
    _claim_rows(ctx, labels.judge, labels.judge_lines, d / "judge_label.csv", results)
    _claim_rows(ctx, labels.hand, labels.hand_lines, d / "claim_label.csv", results)


def _known(ctx: Context, path: Path, number: int, question_id: str) -> None:
    if question_id not in ctx.questions:
        raise LabelError(f"{path} line {number}: unknown question {question_id}")


def _twin(labels: Labels, path: Path, premise) -> None:
    if premise.twin_id is None:
        return
    twin = labels.premises.get(premise.twin_id)
    if twin is None or twin.false == premise.false or twin.twin_id != premise.question_id:
        raise LabelError(f"{path} line {premise.line}: twin {premise.twin_id} must be a "
                         "premise row with the opposite premise that names this row as its twin")


def _claim_rows(ctx: Context, rows: dict[tuple[str, int], str], lines: dict[tuple[str, int], int],
                path: Path, results: Sequence[Result]) -> None:
    """A judge or hand label row names a quote claim of the question's answer; the lead
    line (claim 0) is checked by rule only (DESIGN 6.4)."""
    claims = {r.question["id"]: split_claims(r.response) for r in results}
    for question_id, index in rows:
        number = lines.get((question_id, index), 0)
        _known(ctx, path, number, question_id)
        answer = claims.get(question_id, [])
        if index >= len(answer) or answer[index].kind != "quote":
            raise LabelError(f"{path} line {number}: {question_id} has no quote claim {index} "
                             "(claim 0 is the lead line, checked by rule only)")
