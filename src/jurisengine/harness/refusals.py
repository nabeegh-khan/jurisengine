"""DESIGN 6.10: refusals at scale. Runs the refusal cases and answerable controls (refusal_cases), scores
precision and recall with Wilson intervals, lists every wrong refusal, and gives a cause from the trace
for each of B-public's wrong refusals. Memory adapter, extractive generator, no model call.

    python -m jurisengine.harness.refusals ."""
import shutil
import sys
from collections import Counter
from pathlib import Path

from .intervals import wilson
from .paired import AS_OF, _append
from .refusal_cases import Case, _rows, build_cases, build_controls, seed_rows

B_PUBLIC_NOTE = "DESIGN 6.7, 'Refusal precision on termination notice (14 Nov 2026)'"
KIND_ORDER = ("not_covered", "out_of_scope", "absent_section", "missing_facts", "outside_window")
# the trace step whose check each kind is built to fire (verifier pass 1, #196): the last before `refuse`
DECIDING_STEP = {"not_covered": {"coverage"}, "out_of_scope": {"topic", "concept_scope"},
                 "absent_section": {"sections"}, "missing_facts": {"resolve"}, "outside_window": {"window"}}


def _seed(root: Path, workdir: Path) -> Path:
    seed = Path(workdir) / "seed"
    shutil.copytree(Path(root) / "data" / "seed", seed, dirs_exist_ok=True)
    for table, rows in seed_rows(root).items():
        _append(seed / f"{table}.csv", rows)
    return seed


def _ask(case: Case, ports, locale, generator):
    from ..service.pipeline import Request, answer
    return answer(Request(case.text, case.person_id, case.employer_id, case.jurisdiction, case.as_of), ports,
                  locale, generator)


def _code(outcome) -> str:
    return "answer" if outcome.status == "answer" else outcome.reason_code


def _verdict(case: Case, outcome) -> str:
    """correct, answered, other_code (another code, or for missing facts other clarifying facts), or
    other_step (the expected code, decided by a check other than the kind's own)."""
    if outcome.status == "answer":
        return "answered"
    if _code(outcome) != case.expected_code:
        return "other_code"
    if case.kind == "missing_facts" and tuple(c["code"] for c in outcome.clarify) != case.expected_clarify:
        return "other_code"
    return "correct" if _deciding_step(outcome) in DECIDING_STEP[case.kind] else "other_step"


def _deciding_step(outcome) -> str:
    """The last trace step before the refusal itself."""
    return next(s["step"] for s in reversed(outcome.trace) if s["step"] != "refuse")


def _cause(outcome) -> str:
    topic = next((s for s in outcome.trace if s["step"] == "topic"), None)
    if topic is not None and topic["topic"] is None:
        return "no topic rule placed it"
    retrieve = next((s for s in outcome.trace if s["step"] == "retrieve"), None)
    if retrieve is not None and not retrieve["hits"] and not retrieve["pinned"]:
        return "placed in its topic; nothing retrieved"
    return "other: " + ", ".join(s["step"] for s in outcome.trace)


def _b_public(root: Path, ports, locale, generator) -> list[dict]:
    wrong = []
    for row in _rows(Path(root) / "data" / "public" / "question.csv"):
        if row["expected"] != "answer":
            continue
        case = Case(row["id"], "b_public", row["text"], row["jurisdiction"], "", None, None, row["jurisdiction"],
                    AS_OF, "answer")
        outcome = _ask(case, ports, locale, generator)
        if outcome.status != "answer":
            wrong.append({"id": row["id"], "text": row["text"], "code": outcome.reason_code,
                          "cause": _cause(outcome), "note": B_PUBLIC_NOTE})
    return wrong


def _rate(k: int, n: int) -> tuple[float, tuple[float, float]]:
    return (k / n, wilson(k, n)) if n else (0.0, (0.0, 1.0))


def run(root: Path, workdir: Path) -> dict:
    from ..service.adapters import open_ports
    from ..service.generators import generator_named
    from ..service.locale import load_locale
    root = Path(root)
    cases, controls = build_cases(root), build_controls(root)
    locale, generator = load_locale("en"), generator_named("extractive")
    by_kind = {k: Counter() for k in KIND_ORDER}
    missed, wrong_refusals = [], []
    with open_ports("memory", root / "data" / "corpus", _seed(root, workdir), "en") as ports:
        for case in cases:
            outcome = _ask(case, ports, locale, generator)
            tally = by_kind[case.kind]
            tally["n"] += 1
            verdict = _verdict(case, outcome)
            tally[verdict] += 1
            if verdict != "correct":
                clarify = ",".join(c["code"] for c in outcome.clarify)
                missed.append(f"{case.id}: expected {case.expected_code}"
                              f"{' ' + ','.join(case.expected_clarify) if case.expected_clarify else ''}, "
                              f"got {_code(outcome)}{' ' + clarify if clarify else ''} at step "
                              f"{_deciding_step(outcome)}")
        refused_controls = 0
        for case in controls:
            outcome = _ask(case, ports, locale, generator)
            if outcome.status != "answer":
                refused_controls += 1
                wrong_refusals.append(f"{case.id}: {outcome.reason_code} ({_cause(outcome)})")
        b_public = _b_public(root, ports, locale, generator)
    correct = sum(t["correct"] for t in by_kind.values())
    refused = sum(t["n"] - t["answered"] for t in by_kind.values()) + refused_controls
    recall, recall_ci = _rate(correct, len(cases))
    precision, precision_ci = _rate(correct, refused)
    return {"counts": {"cases": len(cases), "controls": len(controls), "correct": correct, "refused": refused,
                       "refused_controls": refused_controls},
            "by_kind": {k: dict(v) for k, v in by_kind.items()}, "recall": recall, "recall_interval": recall_ci,
            "precision": precision, "precision_interval": precision_ci, "missed": missed,
            "wrong_refusals": wrong_refusals, "b_public_wrong": b_public}


def _pct(rate: float, ci: tuple[float, float]) -> str:
    return f"{rate:.4f} (Wilson 95% {ci[0]:.4f} to {ci[1]:.4f})"


def format_report(result: dict) -> list[str]:
    c = result["counts"]
    lines = [f"refusal cases: {c['cases']}; answerable controls: {c['controls']}",
             f"recall (correct refusals {c['correct']} of {c['cases']} expected): "
             + _pct(result["recall"], result["recall_interval"]),
             f"precision (correct refusals {c['correct']} of {c['refused']} refusals): "
             + _pct(result["precision"], result["precision_interval"])]
    for kind in KIND_ORDER:
        t = result["by_kind"][kind]
        rate, ci = _rate(t.get("correct", 0), t["n"])
        lines.append(f"  {kind}: n {t['n']}; correct {t.get('correct', 0)}; answered {t.get('answered', 0)}; "
                     f"other code or clarifying facts {t.get('other_code', 0)}; "
                     f"right code from another check {t.get('other_step', 0)}; recall {_pct(rate, ci)}")
    lines.append(f"wrong refusals (expected an answer): {c['refused_controls']}")
    lines += [f"  {line}" for line in result["wrong_refusals"]]
    lines.append(f"expected refusals not refused by their own check: {len(result['missed'])}")
    lines += [f"  {line}" for line in result["missed"]]
    lines.append(f"B-public wrong refusals and their causes: {len(result['b_public_wrong'])}")
    lines += [f"  {w['id']} ({w['code']}): {w['cause']}; \"{w['text']}\"; see {w['note']}"
              for w in result["b_public_wrong"]]
    return lines


def main(argv: list[str] | None = None) -> int:
    import tempfile
    root = Path(argv[0]) if argv else Path.cwd()
    with tempfile.TemporaryDirectory() as tmp:
        result = run(root, Path(tmp))
    print("\n".join(format_report(result)))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
