"""db/migrations/0002_embedding_dimension.sql turns the old dimensionless column into vector(1536)
on a database whose embeddings are all null (DESIGN 5.33; verifier pass 1 on #203)."""
from pathlib import Path

import pytest

pytestmark = pytest.mark.db

MIGRATION = Path(__file__).resolve().parents[1] / "db" / "migrations" / "0002_embedding_dimension.sql"
TYPE = ("SELECT format_type(atttypid, atttypmod) FROM pg_attribute"
        " WHERE attrelid = 'section_text'::regclass AND attname = 'embedding'")


def test_the_migration_gives_the_old_column_the_chosen_dimension(conn):
    conn.execute("ALTER TABLE section_text ALTER COLUMN embedding TYPE public.vector")
    assert conn.execute(TYPE).fetchone()[0] == "vector"
    conn.execute(MIGRATION.read_text(encoding="utf-8"))
    assert conn.execute(TYPE).fetchone()[0] == "vector(1536)"
