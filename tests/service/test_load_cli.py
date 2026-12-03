"""Loader command line (DESIGN 5.4, D11): env-only connection string, schema on
an empty database, one transaction, refusal to load twice."""
import uuid

import pytest

from jurisengine.load.__main__ import main
from test_pg_ports import FIXTURES, SEED


def write_files(tmp_path):
    corpus, seed = tmp_path / "corpus", tmp_path / "seed"
    corpus.mkdir()
    seed.mkdir()
    for name, body in FIXTURES.items():
        (corpus / name).write_text(body, encoding="utf-8")
    for name, body in SEED.items():
        (seed / name).write_text(body, encoding="utf-8")
    return ["--fixtures", str(corpus), "--seed", str(seed)]


def test_missing_environment_variable_is_an_input_error(tmp_path, monkeypatch, capsys):
    monkeypatch.delenv("JRAG_DATABASE_URL", raising=False)
    assert main(write_files(tmp_path)) == 2
    assert "set JRAG_DATABASE_URL" in capsys.readouterr().err


@pytest.fixture
def fresh_schema_url(database_url, monkeypatch):
    """JRAG_DATABASE_URL pointing at an empty schema of the test database; dropped afterwards."""
    import psycopg

    name = f"load_{uuid.uuid4().hex[:8]}"
    with psycopg.connect(database_url, autocommit=True) as conn:
        conn.execute(f"CREATE SCHEMA {name}")
    joiner = "&" if "?" in database_url else "?"
    monkeypatch.setenv("JRAG_DATABASE_URL", f"{database_url}{joiner}options=-csearch_path%3D{name},public")
    yield name
    with psycopg.connect(database_url, autocommit=True) as conn:
        conn.execute(f"DROP SCHEMA {name} CASCADE")


@pytest.mark.db
def test_loads_an_empty_database_then_refuses_a_second_load(tmp_path, fresh_schema_url, capsys):
    args = write_files(tmp_path)
    assert main(args) == 0
    assert capsys.readouterr().out.strip() == "schema applied; loaded 2 instrument file(s), 6 provisions, 0 questions"
    assert main(args) == 1
    assert "already holds instruments" in capsys.readouterr().err


@pytest.mark.db
def test_a_bad_seed_row_rolls_back_the_schema_too(tmp_path, fresh_schema_url, database_url, capsys):
    import psycopg

    args = write_files(tmp_path)
    (tmp_path / "seed" / "location.csv").write_text("id,jurisdiction,exists_from,exists_to\nl1,XX,2025-01-01,\n",
                                                    encoding="utf-8")
    assert main(args) == 1
    with psycopg.connect(database_url) as conn:
        tables = conn.execute("SELECT count(*) FROM pg_tables WHERE schemaname = %s",
                              (fresh_schema_url,)).fetchone()[0]
    assert tables == 0
