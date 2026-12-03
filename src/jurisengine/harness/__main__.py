"""python -m jurisengine.harness --run RUN.jsonl --fixtures DIR --seed DIR [--questions DIR]
    [--labels DIR] [--adapter NAME]
python -m jurisengine.harness --error-log LOG.jsonl --fixtures DIR --seed DIR

With --run: one PASS/FAIL/SKIP line per metric and slice, after an INFO outcomes line per
slice; exit 1 if a hard gate fails (DESIGN 6.1, D7). With --error-log: the error log's
detection and non-recurrence lines (DESIGN 6.5, error_log_report.py). Exactly one of --run and
--error-log; both, or neither, is a usage error (exit 2).
"""
import argparse
import sys
from pathlib import Path

from ..snapshot import build_snapshot
from .context import Context, Result
from .error_log_report import run_error_log
from .label_checks import check_labels
from .labels import LabelError, read_labels
from .report import run_harness
from .runfile import RunFileError, completeness, read_run

RUN_ONLY = ("questions", "labels", "adapter")


def main(argv: list[str] | None = None) -> int:
    parser = _parser()
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):  # an ID outside the console code page must not crash
        sys.stdout.reconfigure(errors="backslashreplace")
    if args.error_log is not None:
        given = [f"--{name}" for name in RUN_ONLY if getattr(args, name) is not None]
        if given:  # the log always replays on the memory adapter over the seed's questions (6.5)
            parser.error(f"--error-log does not take {', '.join(given)}")
        return run_error_log(args.error_log, args.fixtures, args.seed)
    return _run_file(args)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m jurisengine.harness")
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--run", type=Path, help="run file to score (DESIGN 6.1)")
    source.add_argument("--error-log", type=Path,
                        help="error log to check and replay, in place of --run (DESIGN 6.5)")
    parser.add_argument("--fixtures", type=Path, required=True)
    parser.add_argument("--seed", type=Path, required=True)
    parser.add_argument("--questions", type=Path,
                        help="question set replacing the seed's question tables (DESIGN 5.3)")
    parser.add_argument("--adapter",
                        help="the service adapter the run was measured on (D9); default unnamed")
    parser.add_argument("--labels", type=Path,
                        help="labels directory for the 6.4 metrics (DESIGN 6.4)")
    return parser


def _run_file(args: argparse.Namespace) -> int:
    print(f"INFO adapter {'unnamed' if args.adapter is None else args.adapter}")
    ctx = Context.from_snapshot(build_snapshot(args.fixtures, args.seed, args.questions))
    try:
        run = read_run(args.run)
        labels = read_labels(args.labels) if args.labels else None
    except (RunFileError, LabelError) as err:  # an input error, not a failed gate (DESIGN 6.1)
        print(f"error: {err}", file=sys.stderr)
        return 2
    results = [Result(ctx.questions[line["question_id"]], line["response"], line["as_of"])
               for line in run if line["question_id"] in ctx.questions]
    try:
        if labels is not None:  # every label problem before any report line (DESIGN 6.4)
            check_labels(ctx, labels, results)
    except LabelError as err:
        print(f"error: {err}", file=sys.stderr)
        return 2
    problems = completeness(set(ctx.questions), [line["question_id"] for line in run])
    print(completeness_line(problems, len(ctx.questions)))
    lines, ok = run_harness(ctx, results, labels)
    print("\n".join(lines))
    return 0 if ok and not problems else 1


def completeness_line(problems: list[str], n: int) -> str:
    """The run_completeness line in the common report format (DESIGN 6.1)."""
    head = f"run_completeness overall: {len(problems)} (threshold 0, n={n})"
    return f"FAIL {head}: {', '.join(problems)}" if problems else f"PASS {head}"


if __name__ == "__main__":
    sys.exit(main())
