"""python -m jurisengine.shifts DATASET_DIR REQUEST.json [--json] [--fixtures DIR] [--seed DIR]

Overtime from shift records (DESIGN 5.21) on the in-memory adapter: each segment's period lines,
the combined total, the gaps and the claim; --json prints the whole output. A refusal is an
answer (exit 0); an unreadable request or corpus exits 2 with one error line."""
import argparse
import json
import sys
from pathlib import Path

from ..period.report import render_text
from ..service.memory_ports import MemoryPorts
from .run import run

ROOT = Path(__file__).resolve().parents[3]


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        raw = json.loads(args.request.read_text(encoding="utf-8-sig"))
        ports = MemoryPorts.from_files(sorted(args.fixtures.glob("*.txt")), args.seed, "en")
    except (OSError, ValueError) as error:  # OSError: missing or locked; ValueError: JSON, UTF-8, fixture
        print(f"error: {args.request}: {error}", file=sys.stderr)
        return 2
    result = run(args.dataset, raw, ports, args.fixtures / "sections")
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2, default=str))
    else:
        sys.stdout.write(render(result))
    return 0


def render(result: dict) -> str:
    """The text form: a heading, each segment's 5.20 text, then the combined lines."""
    span = result["range"] or {}
    heading = f"{result['employee_key'] or 'no employee'}, {span.get('from')} to {span.get('to')}"
    lines = [f"Overtime from shift records: {heading}: {result['status']}"]
    if result["status"] == "REFUSED":
        lines.append(f"Refused: {result['message']}")
    for segment in result["segments"]:
        lines.append(f"Segment {segment['start']} to {segment['end']}:")
        lines += [f"  {line}" for line in render_text(segment["result"]).splitlines()]
        lines += [f"  Day {d['date']}: {d['hours']:g} hours ({d['citation']} '{d['term']}')" for d in segment["days"]]
    total = result["total_overtime_hours"]
    if total:
        places = ", ".join(f"{k} {v:g}" for k, v in total["by_jurisdiction"].items())
        lines.append(f"Total overtime required: {total['total']:g} hours ({places})")
    lines += [f"Gap: {g['start']} to {g['end']}: {g['reason']}" for g in result["gaps"]]
    if result["claim"]:
        claim = result["claim"]
        lines.append(f"Claimed: {claim['claimed']:g} hours. Required: {claim['required']:g} hours. "
                     f"Difference: {claim['difference']:+g} hours.")
        lines.append(claim["fact_line"])
    lines += [f"Note: {n}" for n in result["notes"]]
    return "\n".join(lines) + "\n"


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m jurisengine.shifts", description=__doc__.splitlines()[2])
    parser.add_argument("dataset", type=Path, help="Dataset D: shift.csv, attribute.csv, location.csv")
    parser.add_argument("request", type=Path, help="the request (JSON, DESIGN 5.21)")
    parser.add_argument("--json", action="store_true", help="print the full output as JSON")
    parser.add_argument("--fixtures", type=Path, default=ROOT / "data" / "corpus", help="statute fixtures")
    parser.add_argument("--seed", type=Path, default=ROOT / "data" / "seed", help="seed CSV directory")
    return parser


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
