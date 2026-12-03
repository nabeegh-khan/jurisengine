"""S4 ablation (DESIGN 6.2): the same question set through one configuration, counts only.

    python -m jurisengine.harness.ablation --fixtures F [F ...] --seed DIR [--questions DIR]
           --config B|D [--as-of DATE]

A measurement, never a service option: the filter-off adapter lives here, and nothing
in jurisengine.service imports this module."""
import argparse
import json
import sys
from dataclasses import asdict, dataclass
from datetime import date
from pathlib import Path

from ..counting import jurisdiction_of as _jurisdiction
from ..counting import read_rows as _rows
from ..counting import resolves as _resolves
from ..service.cli import _request, response_dict
from ..service.locale import load_locale
from ..service.memory_ports import MIN_SCORE, MemoryPorts, _in_force
from ..service.pipeline import answer
from ..service.retrieval import Bm25
from ..service.score import outcome_matches

ANY = object()  # index key: every loaded jurisdiction


@dataclass(frozen=True)
class Config:
    retrieval: str
    runnable: bool


CONFIGS = {
    "A": Config("none: model alone", False),
    "B": Config("jurisdiction filter off", True),
    "C": Config("filter off, jurisdiction stated in the prompt", False),
    "D": Config("full pipeline", True),
}


class FilterOffPorts(MemoryPorts):
    """The in-memory adapter with D1's jurisdiction filter removed from `retrieve` only:
    one BM25 index over every loaded jurisdiction's in-force sections. Topic-cell pins,
    lookup and the out-of-force check keep the filter (DESIGN 6.2)."""

    @classmethod
    def wrap(cls, ports: MemoryPorts) -> "FilterOffPorts":
        return cls(ports._sections, ports._instruments, ports._tables, ports._rules, ports._refs, ports._pairs,
                   ports._concepts)  # DESIGN 5.18: the concept rows too, so B refuses as D does

    def retrieve(self, question, jurisdiction, as_of, needed=MIN_SCORE):
        return self._ranked(question, ANY, as_of, in_force=True, needed=needed)

    def _index(self, jurisdiction, as_of, in_force):
        if jurisdiction is not ANY:
            return super()._index(jurisdiction, as_of, in_force)
        key = ("*", as_of, in_force)
        if key not in self._indexes:
            pool = {s.ref.id: s for s in self._sections if _in_force(s.ref, as_of) == in_force}
            self._indexes[key] = (pool, Bm25({i: s.text for i, s in pool.items()}))
        return self._indexes[key]


def ports_for(config: str, ports: MemoryPorts) -> MemoryPorts:
    if not CONFIGS[config].runnable:
        raise ValueError(f"config {config} needs a model call (DESIGN 6.2); not runnable yet")
    return FilterOffPorts.wrap(ports) if config == "B" else ports


def run_config(config: str, ports: MemoryPorts, questions_dir: Path, as_of: date) -> dict:
    """Counts for one configuration over the question set in `questions_dir` (6.2)."""
    run_ports = ports_for(config, ports)
    locale = load_locale("en")
    questions = _rows(questions_dir / "question.csv")
    expected: dict[str, list[str]] = {}
    for row in _rows(questions_dir / "question_section.csv"):
        expected.setdefault(row["question_id"], []).append(row["section_id"])
    counts = dict.fromkeys(("questions", "retrieved", "retrieved_foreign", "questions_with_foreign",
                            "draft_cited_foreign", "served_cited_foreign", "citations",
                            "citations_resolving", "outcome_matches", "answered", "refused_correctly",
                            "refused_wrongly", "answered_wrongly", "stable"), 0)
    for q in questions:
        request = _request(q, as_of)
        first = answer(request, run_ports, locale)
        second = answer(request, run_ports, locale)
        body = response_dict(first, q["id"], as_of)
        _tally(counts, q, body, expected.get(q["id"], []), ports, as_of)
        counts["stable"] += body == response_dict(second, q["id"], as_of)
    return counts


def _tally(counts, q, body, expected, ports, as_of) -> None:
    counts["questions"] += 1
    own = body["jurisdiction"]
    # unique ids: a pinned section that BM25 also found appears in both trace lists
    retrieved = list(dict.fromkeys(i for step in body["trace"] if step["step"] == "retrieve"
                                   for i in step["pinned"] + [h["section_id"] for h in step["hits"]]))
    foreign = [i for i in retrieved if _jurisdiction(ports, i) != own]
    counts["retrieved"] += len(retrieved)
    counts["retrieved_foreign"] += len(foreign)
    counts["questions_with_foreign"] += bool(foreign)
    drafted = [i for step in body["trace"] if step["step"] == "generate" for i in step["cited"]]
    counts["draft_cited_foreign"] += sum(_jurisdiction(ports, i) != own for i in drafted)
    served = [c["section_id"] for c in body["citations"]]
    counts["served_cited_foreign"] += sum(_jurisdiction(ports, i) != own for i in served)
    counts["citations"] += len(served)
    counts["citations_resolving"] += sum(_resolves(ports, i, own, as_of) for i in served)
    matched = outcome_matches(q, body, expected)
    counts["outcome_matches"] += matched
    refused = body["status"] == "refusal"
    expects_answer = q["expected"] == "answer"
    if not refused:
        counts["answered" if matched else "answered_wrongly"] += 1
    else:
        counts["refused_correctly" if matched and not expects_answer else "refused_wrongly"] += 1


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="python -m jurisengine.harness.ablation")
    p.add_argument("--fixtures", type=Path, nargs="+", required=True)
    p.add_argument("--seed", type=Path, required=True)
    p.add_argument("--questions", type=Path, help="question set (default: the seed's)")
    p.add_argument("--config", choices=sorted(CONFIGS), required=True)
    p.add_argument("--as-of", type=date.fromisoformat, default=date(2026, 11, 12))
    args = p.parse_args(argv)
    try:
        ports = MemoryPorts.from_files(args.fixtures, args.seed, "en")
        counts = run_config(args.config, ports, args.questions or args.seed, args.as_of)
    except (FileNotFoundError, ValueError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 2
    print(json.dumps({"config": args.config, **asdict(CONFIGS[args.config]), "adapter": "memory",
                      "as_of": args.as_of.isoformat(), **counts}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
