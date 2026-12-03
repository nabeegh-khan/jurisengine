"""DESIGN 6.11: error replay at scale. From the 25 logged rows: detection cases (the row's right outcome,
its logged wrong response, and wrong responses mutated from the seed's confirmed cells), scored by 6.5's
`is_right`; and non-recurrence replays through today's pipeline on the row's date and on three dates
outside the home statute's window. Memory adapter, extractive generator, no model call.

    python -m jurisengine.harness.replay_scale ."""
import sys
from collections import Counter
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path

from ..reference import REASON_CODES
from .error_log import is_right, load_rows, replay
from .intervals import wilson
from .paired import LOADED, _rows, confirmed_cells
from .refusal_cases import windows
from .scored import _matches

REASONS = tuple(sorted(REASON_CODES))
FAR_DATE = date(2027, 7, 1)
KINDS = ("right", "logged", "wrong_section", "sibling_topic", "wrong_jurisdiction", "wrong_code")
DATE_KINDS = ("row_date", "before_window", "after_read_date", "far_date")


@dataclass(frozen=True)
class Detection:
    id: str
    row_id: str
    kind: str
    response: dict
    label: str  # right | wrong


@dataclass(frozen=True)
class Replay:
    id: str
    row_id: str
    date_kind: str
    as_of: date
    expected: dict


def _log(root: Path) -> list[dict]:
    return load_rows(Path(root) / "data" / "errors" / "error_log.jsonl")


def cell_sections(root: Path) -> dict[tuple[str, str], frozenset[str]]:
    confirmed = set(confirmed_cells(root))
    cells: dict[tuple[str, str], set[str]] = {}
    for r in _rows(Path(root) / "data" / "seed" / "topic_cell_section.csv"):
        if (r["topic"], r["jurisdiction"]) in confirmed:
            cells.setdefault((r["topic"], r["jurisdiction"]), set()).add(r["section_id"])
    return {k: frozenset(v) for k, v in cells.items()}


def _answer(jurisdiction: str, sections) -> dict:
    return {"status": "answer", "jurisdiction": jurisdiction, "reason_code": None,
            "citations": [{"section_id": s} for s in sorted(sections)], "caveats": []}


def _refusal(jurisdiction: str, code: str) -> dict:
    return {"status": "refusal", "jurisdiction": jurisdiction, "reason_code": code, "citations": [], "caveats": []}


def _hits(sections, expected: list[str]) -> bool:
    return any(_matches(s, e) for s in sections for e in expected)


def _mutants(row: dict, cells: dict) -> list[tuple[str, dict]]:
    """(kind, wrong response) for one row (DESIGN 6.11 kind 1)."""
    exp = row["expected"]
    home, wanted = exp["jurisdiction"], exp["sections"]
    home_cells = {t: s for (t, j), s in sorted(cells.items()) if j == home}
    out: list[tuple[str, dict]] = []
    others = sorted(j for j in LOADED if j != home)
    if exp["status"] == "answer":
        own = {t: s for t, s in home_cells.items() if _hits(s, wanted)}  # may hold another right answer
        topic = min(own, key=lambda t: (len(own[t]), t))  # the narrowest cell: weekly, not averaging
        pool = sorted(set().union(*home_cells.values()) - set().union(*own.values()))
        out += [("wrong_section", _answer(home, [s])) for s in pool]
        out += [("sibling_topic", _answer(home, s)) for s in home_cells.values() if not _hits(s, wanted)]
        out += [("wrong_jurisdiction", _answer(j, cells[(topic, j)])) for j in others if (topic, j) in cells]
        out += [("wrong_code", _refusal(home, code)) for code in REASONS]
    else:
        out += [("sibling_topic", _answer(home, s)) for s in home_cells.values()]
        out += [("wrong_jurisdiction", _refusal(j, exp["reason_code"])) for j in others]
        out += [("wrong_code", _refusal(home, code)) for code in REASONS if code != exp["reason_code"]]
    return out


def build_detection(root: Path) -> list[Detection]:
    cells = cell_sections(root)
    cases = []
    for row in _log(root):
        exp = row["expected"]
        right = (_answer(exp["jurisdiction"], wanted[:1]) if (wanted := exp["sections"]) and exp["status"] == "answer"
                 else _refusal(exp["jurisdiction"], exp["reason_code"]))
        cases += [Detection(f"{row['id']}|right", row["id"], "right", right, "right"),
                  Detection(f"{row['id']}|logged", row["id"], "logged", row["wrong"], "wrong")]
        counter: Counter = Counter()
        for kind, response in _mutants(row, cells):
            counter[kind] += 1
            cases.append(Detection(f"{row['id']}|{kind}|{counter[kind]}", row["id"], kind, response, "wrong"))
    return cases


def build_replays(root: Path) -> list[Replay]:
    spans = windows(root)
    cases = []
    for row in _log(root):
        exp, home = row["expected"], row["expected"]["jurisdiction"]
        cases.append(Replay(f"{row['id']}|row_date", row["id"], "row_date",
                            date.fromisoformat(row["request"]["as_of"]), exp))
        if home not in spans:
            raise ValueError(f"row {row['id']}: home {home} has no loaded statute; DESIGN 6.11 expects one")
        start, end = spans[home]
        off = {"reason_code": "OUTSIDE_CONSOLIDATION", "status": "refusal", "sections": [], "jurisdiction": home,
               "notices": None}
        for kind, day in zip(DATE_KINDS[1:], (start - timedelta(days=1), end + timedelta(days=1), FAR_DATE)):
            cases.append(Replay(f"{row['id']}|{kind}", row["id"], kind, day, off))
    return cases


def _rate(k: int, n: int) -> str:
    lo, hi = wilson(k, n)
    return f"{k} of {n} ({k / n:.4f}; Wilson 95% {lo:.4f} to {hi:.4f})"


def run(root: Path, replays: bool = True) -> dict:
    root = Path(root)
    rows = {r["id"]: r for r in _log(root)}
    detection = {k: Counter() for k in KINDS}
    failures = []
    for case in build_detection(root):
        scored = "right" if is_right(rows[case.row_id], case.response) else "wrong"
        detection[case.kind]["n"] += 1
        detection[case.kind][f"scored_{scored}"] += 1
        if scored != case.label:
            failures.append(f"{case.id}: labelled {case.label}, scored {scored}")
    replay_counts: dict[str, Counter] = {k: Counter() for k in DATE_KINDS}
    replay_failures = []
    for case in (build_replays(root) if replays else []):
        row = rows[case.row_id]
        moved = {**row, "request": {**row["request"], "as_of": case.as_of.isoformat()}, "expected": case.expected}
        response = replay(moved)
        replay_counts[case.date_kind]["n"] += 1
        if is_right(moved, response):
            replay_counts[case.date_kind]["correct"] += 1
        else:
            replay_failures.append(f"{case.id}: got {response.get('status')} {response.get('reason_code')}")
    total = Counter()
    for c in replay_counts.values():
        total.update(c)
    return {"detection": {k: dict(v) for k, v in detection.items()}, "detection_failures": failures,
            "replay": dict(total), "replay_by_date": {k: dict(v) for k, v in replay_counts.items()},
            "replay_failures": replay_failures}


def format_report(result: dict) -> list[str]:
    d = result["detection"]
    wrong_n = sum(d[k]["n"] for k in KINDS[1:])
    wrong_ok = sum(d[k].get("scored_wrong", 0) for k in KINDS[1:])
    lines = [f"detection cases: {wrong_n + d['right']['n']}; non-recurrence replays: {result['replay'].get('n', 0)}",
             "detection: wrong responses scored wrong " + _rate(wrong_ok, wrong_n),
             "detection: right responses scored right " + _rate(d["right"].get("scored_right", 0), d["right"]["n"])]
    lines += [f"  {k}: " + _rate(d[k].get("scored_wrong", 0), d[k]["n"]) for k in KINDS[1:]]
    lines.append(f"detection failures: {len(result['detection_failures'])}")
    lines += [f"  {f}" for f in result["detection_failures"]]
    r = result["replay"]
    lines.append("non-recurrence: correct outcome " + _rate(r.get("correct", 0), r.get("n", 0)))
    lines += [f"  {k}: " + _rate(v.get("correct", 0), v["n"]) for k, v in result["replay_by_date"].items()]
    lines.append(f"non-recurrence failures: {len(result['replay_failures'])}")
    lines += [f"  {f}" for f in result["replay_failures"]]
    return lines


def main(argv: list[str] | None = None) -> int:
    root = Path(argv[0]) if argv else Path.cwd()
    print("\n".join(format_report(run(root))))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
