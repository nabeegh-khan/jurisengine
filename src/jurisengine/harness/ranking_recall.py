"""python -m jurisengine.harness.ranking_recall --run FILE --questions DIR

Ranking-only top-three recall (DESIGN 5.33): for each answered question with expected sections,
whether any, and whether every, expected section is in the top three of the ranking before the
topic-cell pin (the retrieve step's `hits`). Prints `any A every E n N`."""
import argparse
import csv
import json
import sys
from pathlib import Path

TOP = 3


def recall(rows, expected: dict[str, set[str]]) -> dict[str, int]:
    counts = {"any": 0, "every": 0, "n": 0}
    for row in rows:
        response, wanted = row["response"], expected.get(row["question_id"])
        if response["status"] != "answer" or not wanted:
            continue
        step = next((s for s in response["trace"] if s.get("step") == "retrieve"), None)
        if step is None:
            continue
        top = {h["section_id"] for h in step["hits"][:TOP]}
        counts["n"] += 1
        counts["any"] += bool(wanted & top)
        counts["every"] += wanted <= top
    return counts


def expected_sections(questions: Path) -> dict[str, set[str]]:
    out: dict[str, set[str]] = {}
    with (questions / "question_section.csv").open(encoding="utf-8") as handle:
        for r in csv.DictReader(handle):
            out.setdefault(r["question_id"], set()).add(r["section_id"])
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m jurisengine.harness.ranking_recall")
    parser.add_argument("--run", type=Path, required=True)
    parser.add_argument("--questions", type=Path, required=True)
    args = parser.parse_args(argv)
    with args.run.open(encoding="utf-8") as handle:
        rows = [json.loads(line) for line in handle]
    c = recall(rows, expected_sections(args.questions))
    print(f"any {c['any']} every {c['every']} n {c['n']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
