"""python -m jurisengine.load.vectors --embeddings FILE --sha256 HEX

Writes stored corpus vectors into section_text.embedding of the database named by
JRAG_DATABASE_URL when that database is already loaded (DESIGN 5.33). The file's SHA-256, the
column type and the exact set of provision IDs are checked before anything is written; batches
of 200, one transaction each; a second run writes nothing. The connection string is never
printed. Exit 0 done, 1 a refused check or a database error, 2 an input error."""
import argparse
import hashlib
import sys
from pathlib import Path

import psycopg

from ..dbconnect import DatabaseConnectError, connect, describe_error
from ..embed import read_vectors
from .seed import LoadError
from .vector_write import check_column, check_ids, write_vectors


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    if not args.embeddings.is_file():
        print(f"error: no vectors file at {args.embeddings}", file=sys.stderr)
        return 2
    expected = args.sha256.strip().lower()
    try:
        digest = _sha256(args.embeddings)
        if digest != expected:
            print(f"error: the vectors file's sha256 is {digest}, not {expected}", file=sys.stderr)
            return 1
        vectors = read_vectors(args.embeddings)
    except OSError as error:
        print(f"error: could not read {args.embeddings} ({type(error).__name__})", file=sys.stderr)
        return 2
    except ValueError as error:  # also json.JSONDecodeError
        print(f"error: {error}", file=sys.stderr)
        return 2
    try:
        conn = connect(autocommit=True)
    except DatabaseConnectError as error:
        print(f"error: {error}", file=sys.stderr)
        return 2
    try:
        check_column(conn)
        matched = check_ids(conn, set(vectors))
        written, kept = write_vectors(conn, vectors)
    except LoadError as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    except psycopg.Error as error:
        print(f"error: {describe_error(error)}", file=sys.stderr)
        return 1
    finally:
        conn.close()
    print(f"vectors file sha256 ok; {matched} provisions match the database; "
          f"wrote {written}, already stored {kept}")
    return 0


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m jurisengine.load.vectors")
    parser.add_argument("--embeddings", type=Path, required=True, help="corpus vectors file (DESIGN 5.33)")
    parser.add_argument("--sha256", required=True, help="the file's expected SHA-256 (hex)")
    return parser


if __name__ == "__main__":
    sys.exit(main())
