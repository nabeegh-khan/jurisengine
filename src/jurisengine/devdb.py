"""A persistent local database for development (D10).

    python -m jurisengine.devdb DATA_DIR [--fixtures DIR] [--seed DIR]

Starts pgserver at DATA_DIR (created if needed), applies db/schema.sql the
first time, optionally loads statute fixtures and seed CSVs in one
transaction, prints the URI and keeps the server up until Enter is pressed.
"""
import argparse
import os
import re
import warnings
from pathlib import Path

import psycopg

from .load import load_fixtures, load_seed

# Resolves from a source checkout or an editable install (pip install -e .), not a wheel.
SCHEMA_SQL = Path(__file__).resolve().parents[2] / "db" / "schema.sql"


LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}
_WINDOWS_DIR = re.compile(r"^[A-Za-z]:[\\/]")


def is_local_database(url: str) -> bool:
    """True only when the connection string surely names a server on this machine: every
    host a local name or a Unix-socket or Windows directory path; no `hostaddr` or
    `service` in the URL, and no PGHOSTADDR or PGSERVICE in the environment (libpq would
    connect elsewhere); and, when no host is given, no PGHOST. The test suite runs DDL, so
    it uses JRAG_DATABASE_URL only when this holds (D11): never the hosted demo database."""
    from psycopg.conninfo import conninfo_to_dict

    params = conninfo_to_dict(url)
    if params.get("hostaddr") or params.get("service"):
        return False
    if os.environ.get("PGHOSTADDR") or os.environ.get("PGSERVICE"):
        return False  # libpq applies these even when the URL names a host (#27)
    hosts = [h for h in str(params.get("host") or "").split(",") if h]
    if not hosts:
        return not os.environ.get("PGHOST")
    return all(h in LOCAL_HOSTS or h.startswith("/") or _WINDOWS_DIR.match(h) for h in hosts)


def _has_schema(conn) -> bool:
    return conn.execute("SELECT to_regclass('instrument') IS NOT NULL").fetchone()[0]


def start(data_dir: Path, fixtures=(), seed: Path | None = None):
    """Return (server, uri). Schema applied once; data loaded only on first start."""
    import pgserver

    server = pgserver.get_server(Path(data_dir), cleanup_mode="stop")
    uri = server.get_uri()
    try:
        with psycopg.connect(uri) as conn:
            if _has_schema(conn):
                if fixtures or seed is not None:
                    warnings.warn(f"{data_dir} already has the schema; fixtures and seed "
                                  "were not loaded (use a new data directory to reload)")
            else:
                conn.execute(SCHEMA_SQL.read_text(encoding="utf-8"))
                load_fixtures(conn, list(fixtures))
                if seed is not None:
                    load_seed(conn, seed)
                conn.commit()  # schema and data in one transaction
    except Exception:
        server.cleanup()
        raise
    return server, uri


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="python -m jurisengine.devdb")
    parser.add_argument("data_dir", type=Path)
    parser.add_argument("--fixtures", type=Path)
    parser.add_argument("--seed", type=Path)
    args = parser.parse_args(argv)
    fixtures = sorted(args.fixtures.glob("*.txt")) if args.fixtures else []
    server, uri = start(args.data_dir, fixtures, args.seed)
    print(uri, flush=True)
    input("Server running; press Enter to stop.\n")
    server.cleanup()


if __name__ == "__main__":
    main()
