"""Write a stub batch for a question set (DESIGN 6.3). Offline: the stub makes no model call.

    python -m jurisengine.sim.generate --questions DIR --out FILE
"""
import argparse
import sys
from pathlib import Path

from ..counting import read_rows
from .fixture import write_batch
from .stub import stub_variants


def generate(questions: Path, out: Path) -> Path:
    """Every stub variant of every question in `questions`/question.csv, in file order."""
    path = Path(questions) / "question.csv"
    rows = read_rows(path)
    empty = [r["id"] for r in rows if not (r["text"] or "").strip()]  # a short row leaves text None
    if empty:
        raise ValueError(f"{path}: question(s) with no text: {', '.join(empty)}")
    return write_batch(out, stub_variants(rows), generator="stub", model=None)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="python -m jurisengine.sim.generate")
    p.add_argument("--questions", type=Path, required=True, help="question set directory")
    p.add_argument("--out", type=Path, required=True, help="batch file to write (JSON lines)")
    args = p.parse_args(argv)
    try:
        generate(args.questions, args.out)
    except (OSError, ValueError) as error:  # an --out that is a directory is an OSError
        print(f"error: {error}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
