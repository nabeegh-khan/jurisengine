"""python -m jurisengine.demo [--adapter memory|postgres] [--fixtures DIR] --seed DIR
                            [--events FILE] [--columns FILE]

The core demo flow (DESIGN 5.9): beat 0 resolves every record of an employment-event file
(default: the synthetic file in data/demo); beats 1 to 3 answer, refuse and replay through
the service pipeline with per-step timing. With --adapter postgres the database comes only
from JRAG_DATABASE_URL (D11) and answers are stored in answer_trace. A real event file and
its column map stay outside the repository (--events, --columns)."""
import argparse
import csv
import sys
from pathlib import Path

from ..service.adapters import ADAPTERS, open_ports
from ..service.trace_store import MemoryTraceStore, PgTraceStore
from .flow import run_flow

ROOT = Path(__file__).resolve().parents[3]
DEFAULT_EVENTS = ROOT / "data" / "demo" / "synthetic_events.csv"


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        if args.adapter == "postgres":
            return _on_postgres(args)
        with open_ports(args.adapter, args.fixtures, args.seed, "en") as ports:
            return run_flow(ports, MemoryTraceStore(), args.events, args.columns)
    except (OSError, csv.Error, ValueError, KeyError) as error:  # OSError: missing, locked or a directory
        print(f"error: {error}", file=sys.stderr)
        return 2  # exit 1 is kept for "a beat is missing"
    except Exception as error:  # a database error mid-run: class name only, never the connection (D11)
        if type(error).__module__.startswith("psycopg"):
            print(f"error: database error ({type(error).__name__})", file=sys.stderr)
            return 2
        raise


def _on_postgres(args) -> int:
    """The connection comes only from JRAG_DATABASE_URL (D11); stored traces are committed so a
    trace ID printed in the demo can be read back later."""
    from ..dbconnect import connect
    from ..service.pg_ports import PgPorts

    with connect() as conn:
        code = run_flow(PgPorts(conn, "en"), PgTraceStore(conn), args.events, args.columns)
        conn.commit()
        return code


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m jurisengine.demo")
    parser.add_argument("--adapter", choices=ADAPTERS, default="memory")
    parser.add_argument("--fixtures", type=Path, help="statute fixtures (needed with --adapter memory)")
    parser.add_argument("--seed", type=Path, required=True)
    parser.add_argument("--events", type=Path, default=DEFAULT_EVENTS,
                        help="employment-event CSV for beat 0 (default: the synthetic file)")
    parser.add_argument("--columns", type=Path, help="JSON map from the file's headers to ours")
    return parser


if __name__ == "__main__":
    sys.exit(main())
