"""python -m jurisengine.period RECORD.json [--json] [--fixtures DIR] [--seed DIR]

Overtime over a period (DESIGN 5.20) on the in-memory adapter: one line per period with its
citation, the total, the gaps and the claim lines; --json prints the whole output. A refusal is
an answer (exit 0); an unreadable record or corpus exits 2 with one error line."""
import argparse
import json
import sys
from pathlib import Path

from ..service.memory_ports import MemoryPorts
from . import calculate
from .inputs import loads
from .report import render_text

ROOT = Path(__file__).resolve().parents[3]


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        raw = loads(args.record.read_text(encoding="utf-8-sig"))
        ports = MemoryPorts.from_files(sorted(args.fixtures.glob("*.txt")), args.seed, "en")
    except (OSError, ValueError) as error:  # OSError: missing or locked; ValueError: JSON, UTF-8, fixture
        print(f"error: {args.record}: {error}", file=sys.stderr)
        return 2
    result = calculate(raw, ports)
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2, default=str))
    else:
        sys.stdout.write(render_text(result, *_heading(raw)))
    return 0


def _heading(raw) -> tuple[str, str]:
    """The worker's name and the range as the record gives them, for the first line only."""
    worker = raw.get("worker") if isinstance(raw, dict) else None
    span = raw.get("range") if isinstance(raw, dict) else None
    name = worker.get("name") if isinstance(worker, dict) else None
    shown = f"{span.get('from')} to {span.get('to')}" if isinstance(span, dict) else ""
    return (name if isinstance(name, str) else ""), shown


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m jurisengine.period", description=__doc__.splitlines()[2])
    parser.add_argument("record", type=Path, help="the period record (JSON, DESIGN 5.20 Input)")
    parser.add_argument("--json", action="store_true", help="print the full output as JSON")
    parser.add_argument("--fixtures", type=Path, default=ROOT / "data" / "corpus", help="statute fixtures")
    parser.add_argument("--seed", type=Path, default=ROOT / "data" / "seed", help="seed CSV directory")
    return parser


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
