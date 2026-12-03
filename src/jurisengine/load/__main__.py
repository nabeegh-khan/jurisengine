"""python -m jurisengine.load --fixtures DIR --seed DIR [--embeddings FILE]

Loads statute fixtures and seed CSVs into the database named by the
environment variable JRAG_DATABASE_URL (DESIGN 5.4, D11): applies
db/schema.sql when there is no `instrument` table, then loads everything in
one transaction, with the corpus vectors of --embeddings when given (DESIGN 5.33). Refuses a
database that already holds instruments. The connection string is never printed."""
import argparse
import sys
from pathlib import Path

import psycopg

from ..dbconnect import DatabaseConnectError, connect, describe_error
from ..embed import read_vectors
from . import LoadError, load_all
from .embeddings import load_embeddings

SCHEMA_SQL = Path(__file__).resolve().parents[3] / "db" / "schema.sql"


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    fixtures = sorted(args.fixtures.glob("*.txt"))
    if not fixtures or not args.seed.is_dir():
        print("error: --fixtures needs *.txt files and --seed must be a directory", file=sys.stderr)
        return 2
    try:
        conn = connect()
    except DatabaseConnectError as error:
        print(f"error: {error}", file=sys.stderr)
        return 2
    with conn:
        try:
            created = _prepare(conn)
            load_all(conn, fixtures, args.seed)
            embedded = load_embeddings(conn, read_vectors(args.embeddings)) if args.embeddings else 0
            conn.commit()
            sections = conn.execute("SELECT count(*) FROM section").fetchone()[0]
            questions = conn.execute("SELECT count(*) FROM question").fetchone()[0]
        except (LoadError, ValueError) as error:
            _rollback(conn)
            print(f"error: {error}", file=sys.stderr)
            return 1
        except psycopg.Error as error:
            _rollback(conn)
            print(f"error: {_describe(error)}", file=sys.stderr)
            return 1
    print(f"{'schema applied; ' if created else ''}loaded {len(fixtures)} instrument file(s), "
          f"{sections} provisions, {questions} questions" + (f", {embedded} vectors" if embedded else ""))
    return 0


_describe = describe_error  # shared with load.vectors (D11)


def _rollback(conn) -> None:
    try:
        conn.rollback()
    except psycopg.Error:
        pass  # the connection is gone; nothing was committed


def _prepare(conn) -> bool:
    """Apply the schema to an empty database; refuse one that already holds instruments."""
    if conn.execute("SELECT to_regclass('instrument') IS NULL").fetchone()[0]:
        conn.execute(SCHEMA_SQL.read_text(encoding="utf-8"))
        return True
    if conn.execute("SELECT count(*) FROM instrument").fetchone()[0]:
        raise LoadError("the database already holds instruments; load into a new database")
    return False


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m jurisengine.load")
    parser.add_argument("--fixtures", type=Path, required=True)
    parser.add_argument("--seed", type=Path, required=True)
    parser.add_argument("--embeddings", type=Path, help="corpus vectors file (DESIGN 5.33)")
    return parser


if __name__ == "__main__":
    sys.exit(main())
