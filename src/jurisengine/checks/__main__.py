"""python -m jurisengine.checks (--fixtures DIR --seed DIR [--terms FILE] | --database) --locales DIR [--as-of DATE]

Seed mode vets statute fixtures, seed CSVs and locale files before they are
loaded; database mode runs the same checks on rows read from the Postgres named
by JRAG_DATABASE_URL (DESIGN 4; never an argument, D11). --terms adds check_terms over a term
pair file (DESIGN 4 check 6, 5.13), in seed mode only: it reads the provisions' loaded text; the
concept_scope.csv beside that file is checked with it (5.18) and must exist.
check_corpus (DESIGN 4 check 7) runs in seed mode when <fixtures>/sections holds the section lists.
Prints one PASS/FAIL line per check; exit 1 if any check fails.
"""
import argparse
import json
import os
import sys
from datetime import date
from dataclasses import asdict
from pathlib import Path

import psycopg

from .. import dbconnect
from ..snapshot import build_snapshot
from .db import DatabaseSnapshotError, read_db_snapshot
from .section_lists import SectionList, read_section_lists
from ..service.concepts import load_concept_scope
from ..service.terms import load_term_pairs
from .report import run_checks

URL_VARIABLE = dbconnect.ENV  # D11: the connection string never comes from an argument


def read_locales(path: Path) -> dict[str, dict[str, str]]:
    return {f.stem: json.loads(f.read_text(encoding="utf-8")) for f in sorted(path.glob("*.json"))}


def read_terms(path: Path | None) -> list[dict[str, str]] | None:
    """The adapters' own loader (one header rule), so a file that passes here also loads there."""
    return None if path is None else [asdict(p) for p in load_term_pairs(path)]


def read_concepts(terms: Path | None) -> list[dict[str, str]] | None:
    """The concept rows beside the term file (DESIGN 5.18), read with the adapters' loader."""
    return None if terms is None else [asdict(r) for r in load_concept_scope(terms.parent / "concept_scope.csv")]


def read_lists(fixtures: Path | None) -> dict[str, SectionList] | None:
    """The section lists sit beside the fixtures they describe (DESIGN 4, check 7); seed mode only."""
    if fixtures is None or not (fixtures / "sections").is_dir():
        return None
    return read_section_lists(fixtures / "sections")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m jurisengine.checks")
    parser.add_argument("--fixtures", type=Path)
    parser.add_argument("--seed", type=Path)
    parser.add_argument("--database", action="store_true",
                        help="read rows from the Postgres named by JRAG_DATABASE_URL")
    parser.add_argument("--locales", type=Path, required=True)
    parser.add_argument("--questions", type=Path,
                        help="question set replacing the seed's question tables (DESIGN 5.3)")
    parser.add_argument("--as-of", type=date.fromisoformat, default=date.today())
    parser.add_argument("--terms", type=Path, help="term pair file (data/terms/term_pair.csv, DESIGN 5.13)")
    args = parser.parse_args(argv)
    _check_mode(parser, args)
    try:
        snapshot = _snapshot(args)
    except psycopg.Error as err:  # never print the message: it can quote the URL and password (D11)
        print(f"error: cannot read the database named by {URL_VARIABLE} ({type(err).__name__})",
              file=sys.stderr)
        return 2
    except (dbconnect.DatabaseConnectError, DatabaseSnapshotError) as err:  # fixed, URL-free text
        print(f"error: {err}", file=sys.stderr)
        return 2
    try:
        term_pairs = read_terms(args.terms)
        concepts = read_concepts(args.terms)
        section_lists = read_lists(args.fixtures)
    except (OSError, ValueError) as err:  # a missing file, a refused header or a malformed list line
        print(f"error: {err}", file=sys.stderr)
        return 2
    lines, ok = run_checks(snapshot, read_locales(args.locales), args.as_of, term_pairs, section_lists,
                           concepts)
    print("\n".join(lines))
    return 0 if ok else 1


def _check_mode(parser: argparse.ArgumentParser, args) -> None:
    files = any(x is not None for x in (args.fixtures, args.seed, args.questions, args.terms))
    if args.database and files:
        parser.error("--database excludes --fixtures, --seed, --questions and --terms")
    if not args.database and (args.fixtures is None or args.seed is None):
        parser.error("give --fixtures and --seed, or --database")
    if args.database and not os.environ.get(URL_VARIABLE):
        parser.error(f"--database needs the environment variable {URL_VARIABLE}")


def open_database():
    """The one connection path (D11): dbconnect reads JRAG_DATABASE_URL and never prints it."""
    return dbconnect.connect()


def _snapshot(args) -> dict:
    if not args.database:
        return build_snapshot(args.fixtures, args.seed, args.questions)
    conn = open_database()
    try:
        return read_db_snapshot(conn)
    finally:
        conn.close()


if __name__ == "__main__":
    sys.exit(main())
