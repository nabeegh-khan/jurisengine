"""Audit pass rate (DESIGN 6.14 item 2): over answers served, the share passing every check (a) to (g),
re-applied with the validator's rules (jurisengine.grounding for numbers and quotes; the same in-force rule).

python -m jurisengine.harness.audit_rate ROOT [--out FILE]
Runs the evaluation set, the probe set and B-public through the in-memory service (extractive
generator, as of 2026-11-12) and prints the report committed as data/eval_runs/2026-11-17-audit."""
import argparse
import sys
import tempfile
from collections.abc import Sequence
from pathlib import Path

from ..checks.common import in_force_on
from ..grounding import nonverbatim_quotes, quotes_section, ungrounded_numbers
from ..snapshot import build_snapshot
from .context import Context, Result
from .runfile import read_run

AS_OF = "2026-11-12"
SETS = (("evaluation", None), ("probes", "data/probes"), ("b-public", "data/public"))
CHECKS = ("cites", "resolves", "jurisdiction", "grounded", "quoted", "verbatim", "retrieved")


def explained(response: dict) -> bool:
    """True when the trace shows the section-explanation path (DESIGN 5.29: an `explain` step naming the section)."""
    return any(step.get("step") == "explain" and step.get("section") for step in response.get("trace") or [])


def retrieved_set(response: dict) -> set[str]:
    """The sections the answer was drafted from, read from the trace (D3's first check): the section the
    `explain` step names on the explanation path, else the `retrieve` step's pinned and hit IDs."""
    trace = response.get("trace") or []
    named = [step["section"] for step in trace if step.get("step") == "explain" and step.get("section")]
    if named:
        return set(named)
    retrieve = [step for step in trace if step.get("step") == "retrieve"]
    if not retrieve:
        return set()
    last = retrieve[-1]
    return set(last.get("pinned") or []) | {h["section_id"] for h in last.get("hits") or []}


def provision_text(ctx: Context, section_id: str, as_of) -> str:
    """The section's text and each in-force descendant's, non-empty only, in byte order of ID, joined by a
    line break: the rule of the ports' provision_text (service/memory_ports.py)."""
    rows = sorted((s for s in ctx.sections.values()
                   if (s["id"] == section_id or s["id"].startswith(section_id + "("))
                   and s.get("text") and in_force_on(s, as_of)), key=lambda s: s["id"].encode())
    return "\n".join(s["text"] for s in rows)


def cited_text(ctx: Context, section_id: str, as_of, explanation: bool) -> str:
    """The text the pipeline quoted from: provision_text on the explanation path, else the own text."""
    if explanation:
        return provision_text(ctx, section_id, as_of)
    return (ctx.sections.get(section_id) or {}).get("text") or ""


def _cited(ctx: Context, r: Result) -> list[tuple[str, str, str]]:
    explanation = explained(r.response)
    return [(c["section_id"], c.get("citation") or "", cited_text(ctx, c["section_id"], r.as_of, explanation))
            for c in r.response.get("citations") or []]


def failed_checks(ctx: Context, r: Result) -> list[str]:
    """The checks (a) to (g) that a served answer fails, in CHECKS order; empty when it passes."""
    text = r.response.get("text") or ""
    cited = _cited(ctx, r)
    expected = r.question.get("jurisdiction")
    labels = [label for sid, citation, _ in cited for label in (citation, sid)]
    failed = {
        "cites": not cited,
        "resolves": not all(ctx.resolves(sid, r.response.get("jurisdiction"), r.as_of) for sid, _, _ in cited),
        "jurisdiction": any(expected is None or ctx.jurisdiction_of(sid) != expected for sid, _, _ in cited),
        "grounded": bool(ungrounded_numbers(text, labels, [body for _, _, body in cited])),
        "quoted": not all(quotes_section(text, body) for _, _, body in cited),
        "verbatim": bool(nonverbatim_quotes(text, cited)),
        "retrieved": not {sid for sid, _, _ in cited} <= retrieved_set(r.response),
    }
    return [name for name in CHECKS if failed[name]]


def tally(ctx: Context, results: Sequence[Result]) -> tuple[int, int, dict[str, list[str]]]:
    """(passing, served, failing question id -> its failed checks), over served answers only."""
    served = [r for r in results if r.response.get("status") == "answer"]
    failures = {r.question["id"]: checks for r in served if (checks := failed_checks(ctx, r))}
    return len(served) - len(failures), len(served), failures


def _run_set(root: Path, questions: Path | None, out: Path) -> tuple[Context, list[Result]]:
    from ..service.cli import main as cli
    fixtures, seed = root / "data" / "corpus", root / "data" / "seed"
    args = ["run", "--fixtures", str(fixtures), "--seed", str(seed), "--as-of", AS_OF, "--out", str(out)]
    if cli(args + (["--questions", str(questions)] if questions else [])) != 0:
        raise RuntimeError(f"service run failed for {questions or seed}")
    ctx = Context.from_snapshot(build_snapshot(fixtures, seed, questions))
    return ctx, [Result(ctx.questions[line["question_id"]], line["response"], line["as_of"])
                 for line in read_run(out)]


def report_lines(root: Path) -> list[str]:
    root = Path(root)
    lines = ["audit of served answers (DESIGN 6.14 item 2): in-memory adapter, extractive generator, "
             f"as of {AS_OF}; checks: {', '.join(CHECKS)}"]
    total_passed = total_served = 0
    by_check: dict[str, int] = dict.fromkeys(CHECKS, 0)
    failing: list[str] = []
    with tempfile.TemporaryDirectory() as work:
        for name, rel in SETS:
            questions = root / rel if rel else None
            ctx, results = _run_set(root, questions, Path(work) / f"{name}.jsonl")
            passed, served, failures = tally(ctx, results)
            source = rel or "data/seed"
            lines.append(f"set {name} ({source}): questions {len(results)}; answers served {served}; "
                         f"passing every check {passed}")
            total_passed, total_served = total_passed + passed, total_served + served
            for qid, checks in sorted(failures.items()):
                failing.append(f"  {name} {qid}: {', '.join(checks)}")
                for check in checks:
                    by_check[check] += 1
    lines.append(f"all: answers served {total_served}; passing every check {total_passed}")
    lines.append("answers failing each check: " + ", ".join(f"{c} {by_check[c]}" for c in CHECKS))
    lines.append("failing answers:" + ("" if failing else " none"))
    return lines + failing


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m jurisengine.harness.audit_rate")
    parser.add_argument("root", type=Path)
    parser.add_argument("--out", type=Path, help="write the report here as well as to stdout")
    args = parser.parse_args(argv)
    text = "\n".join(report_lines(args.root)) + "\n"
    sys.stdout.write(text)
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(text, encoding="utf-8", newline="\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
