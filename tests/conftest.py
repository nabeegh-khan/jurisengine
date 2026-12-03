"""Database fixtures for tests marked `db` (DESIGN 3.5, D10).

JRAG_DATABASE_URL set to a local server (CI service container): use it; a non-local
URL, such as the hosted demo database's (D11), is ignored. Otherwise start pgserver
in a temporary directory, deleted afterwards. With neither, db tests skip.
"""
import importlib.util
import os
import uuid
from pathlib import Path

import pytest

from jurisengine.devdb import is_local_database

SCHEMA_SQL = Path(__file__).resolve().parents[1] / "db" / "schema.sql"
_URL = os.environ.get("JRAG_DATABASE_URL")
# The suite runs DDL: it uses JRAG_DATABASE_URL only for a local server, never the hosted
# demo database (D11); otherwise it falls back to pgserver as if the variable were unset.
DATABASE_URL = _URL if _URL and is_local_database(_URL) else None
HAS_PGSERVER = importlib.util.find_spec("pgserver") is not None


def pytest_report_header(config):
    if _URL and not DATABASE_URL:
        return "JRAG_DATABASE_URL names a non-local server: ignored by the tests (D11)"
    return None


def pytest_collection_modifyitems(config, items):
    if DATABASE_URL or HAS_PGSERVER:
        return
    skip = pytest.mark.skip(reason="no JRAG_DATABASE_URL and no pgserver: no Postgres for db tests")
    for item in items:
        if "db" in item.keywords:
            item.add_marker(skip)


@pytest.fixture(scope="session")
def database_url(tmp_path_factory):
    if DATABASE_URL:
        yield DATABASE_URL
        return
    import pgserver

    server = pgserver.get_server(tmp_path_factory.mktemp("pgdata"), cleanup_mode="delete")
    yield server.get_uri()
    server.cleanup()


@pytest.fixture(scope="session")
def db_schema(database_url):
    """Apply db/schema.sql once into a throwaway schema; drop it afterwards."""
    import psycopg

    name = f"test_{uuid.uuid4().hex[:8]}"
    with psycopg.connect(database_url, autocommit=True) as conn:
        conn.execute(f"CREATE SCHEMA {name}")
        conn.execute(f"SET search_path TO {name}, public")
        conn.execute(SCHEMA_SQL.read_text(encoding="utf-8"))
    yield name
    with psycopg.connect(database_url, autocommit=True) as conn:
        conn.execute(f"DROP SCHEMA {name} CASCADE")


@pytest.fixture
def conn(database_url, db_schema):
    """A connection inside one transaction that is rolled back after the test."""
    import psycopg
    from pgvector.psycopg import register_vector

    with psycopg.connect(database_url) as connection:
        connection.execute(f"SET search_path TO {db_schema}, public")
        register_vector(connection)
        yield connection
        connection.rollback()
