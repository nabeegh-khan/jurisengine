"""Replay a saved batch through the pipeline and count (DESIGN 6.3).

    python -m jurisengine.sim.runner --batch FILE --fixtures F [F ...] --seed DIR [--questions DIR] [--as-of DATE]
"""
import argparse
import json
import sys
from dataclasses import replace
from datetime import date
from pathlib import Path

from ..counting import jurisdiction_of as _jurisdiction
from ..counting import read_rows as _rows
from ..counting import resolves as _resolves
from ..service.cli import _request, response_dict
from ..service.locale import load_locale
from ..service.memory_ports import MemoryPorts
from ..service.pipeline import answer
from ..service.score import outcome_matches
from .expect import expectation
from .fixture import read_numbered

KEYS = ("cases", "citations", "citations_resolving", "contaminating_citations", "derivable",
        "outcome_matches", "reason_matches", "answered", "refused_correctly", "refused_wrongly",
        "answered_wrongly", "stable", "other_place", "other_place_records", "other_place_records_same",
        "other_place_records_unresolved", "other_place_records_moved")


def run_batch(batch: Path, fixtures: list[Path], seed: Path, as_of: date, questions: Path | None = None) -> dict:
    numbered = read_numbered(batch)  # a malformed batch fails before the corpus is loaded
    qdir = questions or seed
    bases = {q["id"]: q for q in _rows(qdir / "question.csv")}
    variants = _checked(batch, numbered, bases)
    ports = MemoryPorts.from_files(fixtures, seed, "en")
    locale = load_locale("en")
    sections = _expected_sections(qdir)
    counts = dict.fromkeys(KEYS, 0)
    for v in variants:
        base = bases[v.base_id]
        request = replace(_request(base, as_of), question=v.text)
        body = response_dict(answer(request, ports, locale), v.case_id, as_of)
        again = response_dict(answer(request, ports, locale), v.case_id, as_of)
        _tally(counts, ports, base, body, expectation(v, base), sections.get(v.base_id, []), as_of)
        counts["stable"] += body == again
        if v.kind == "other_place":
            _count_other_place(counts, base, body)
    return counts


def _checked(batch: Path, numbered: list, bases: dict) -> list:
    """The variants, once the batch has at least one and every base_id is in the question set."""
    if not numbered:
        raise ValueError(f"{batch}: no cases in the batch")
    for number, v in numbered:
        if v.base_id not in bases:
            raise ValueError(f"{batch} line {number}: unknown base_id {v.base_id} (not in question.csv)")
    return [v for _, v in numbered]


def _expected_sections(qdir: Path) -> dict[str, list[str]]:
    sections: dict[str, list[str]] = {}
    for row in _rows(qdir / "question_section.csv"):
        sections.setdefault(row["question_id"], []).append(row["section_id"])
    return sections


def _count_other_place(counts, base, body) -> None:
    """An `other_place` case tests the text only when the record resolves the jurisdiction
    (person and employer given); with a jurisdiction override the text cannot move it."""
    counts["other_place"] += 1
    if not (base["person_id"] and base["employer_id"]):
        return
    counts["other_place_records"] += 1
    served = body["jurisdiction"] or ""
    if not served:
        counts["other_place_records_unresolved"] += 1
    elif served == (base["jurisdiction"] or ""):
        counts["other_place_records_same"] += 1
    else:
        counts["other_place_records_moved"] += 1


def _tally(counts, ports, base, body, expected, sections, as_of) -> None:
    counts["cases"] += 1
    cited = [c["section_id"] for c in body["citations"]]
    counts["citations"] += len(cited)
    counts["citations_resolving"] += sum(_resolves(ports, i, body["jurisdiction"], as_of) for i in cited)
    want = base["jurisdiction"] or None  # from the record; an unresolved case cites nothing
    counts["contaminating_citations"] += sum(_jurisdiction(ports, i) != want for i in cited)
    if expected is None:
        return
    counts["derivable"] += 1
    matched = outcome_matches({**base, **expected}, body, sections)
    counts["outcome_matches"] += matched
    counts["reason_matches"] += (body["reason_code"] or "") == (expected["expected_reason"] or "")
    if body["status"] != "refusal":
        counts["answered" if matched else "answered_wrongly"] += 1
    else:
        ok = matched and expected["expected"] != "answer"
        counts["refused_correctly" if ok else "refused_wrongly"] += 1


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="python -m jurisengine.sim.runner")
    p.add_argument("--batch", type=Path, required=True)
    p.add_argument("--fixtures", type=Path, nargs="+", required=True)
    p.add_argument("--seed", type=Path, required=True)
    p.add_argument("--questions", type=Path)
    # a fixed default, the same as-of as CI and the EVAL runs, so a replay gives the same counts
    p.add_argument("--as-of", type=date.fromisoformat, default=date(2026, 11, 12))
    args = p.parse_args(argv)
    try:
        counts = run_batch(args.batch, args.fixtures, args.seed, args.as_of, args.questions)
    except (OSError, ValueError) as error:  # input errors only; a KeyError is a bug
        print(f"error: {error}", file=sys.stderr)
        return 2
    print(json.dumps({"batch": str(args.batch), "adapter": "memory", **counts}))
    return 1 if counts["contaminating_citations"] else 0


if __name__ == "__main__":
    sys.exit(main())
