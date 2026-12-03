"""Vectors into a database that is already loaded (DESIGN 5.33): file hash, column type and the
exact set of provision IDs are checked before anything is written; batches of one transaction
each; a second run writes nothing; the connection string is never printed."""
import hashlib
import json
from pathlib import Path

import psycopg
import pytest

from jurisengine.load import LoadError
from jurisengine.load import vectors as cli
from jurisengine.load.fixtures import load_fixtures
from jurisengine.load.vector_write import batches, check_column, check_ids, write_vectors
from jurisengine.service.embedding import DIMENSION, MODEL

FIXTURE = Path(__file__).parent / "fixtures" / "sample_act.txt"


def _ids(conn):
    rows = conn.execute("SELECT section_id FROM section_text WHERE lang = 'en' AND text <> '' "
                        "ORDER BY section_id").fetchall()
    return [r[0] for r in rows]


def _vectors(ids, value=0.25):
    return {sid: [value + i / 1000] * DIMENSION for i, sid in enumerate(ids)}


def _stored(conn, sid):
    row = conn.execute("SELECT embedding FROM section_text WHERE section_id = %s AND lang = 'en'",
                       (sid,)).fetchone()[0]
    return None if row is None else row.to_list()


def _write_file(path, vectors):
    with path.open("w", encoding="utf-8", newline="\n") as handle:
        for sid, vector in vectors.items():
            handle.write(json.dumps({"section_id": sid, "lang": "en", "model": MODEL,
                                     "embedding": vector}) + "\n")
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_batches_split_in_order():
    assert list(batches(["a", "b", "c", "d", "e"], 2)) == [["a", "b"], ["c", "d"], ["e"]]


@pytest.mark.db
def test_writes_every_vector_then_a_second_run_writes_nothing(conn):
    load_fixtures(conn, [FIXTURE])
    ids = _ids(conn)
    vectors = _vectors(ids)
    assert write_vectors(conn, vectors, batch_size=2) == (len(ids), 0)
    assert _stored(conn, ids[0]) == pytest.approx(vectors[ids[0]])
    assert write_vectors(conn, vectors, batch_size=2) == (0, len(ids))
    assert _stored(conn, ids[-1]) == pytest.approx(vectors[ids[-1]])


@pytest.mark.db
def test_a_changed_vector_is_rewritten_and_only_that_one(conn):
    load_fixtures(conn, [FIXTURE])
    ids = _ids(conn)
    vectors = _vectors(ids)
    write_vectors(conn, vectors)
    vectors[ids[1]] = [0.9] * DIMENSION
    assert write_vectors(conn, vectors) == (1, len(ids) - 1)
    assert _stored(conn, ids[1]) == pytest.approx([0.9] * DIMENSION)


@pytest.mark.db
def test_a_failing_batch_is_rolled_back_and_earlier_batches_stay(conn):
    load_fixtures(conn, [FIXTURE])
    ids = sorted(_ids(conn))  # the order write_vectors batches in
    assert len(ids) >= 3
    vectors = _vectors(ids)
    vectors[ids[-1]] = [float("nan")] * DIMENSION  # pgvector refuses NaN: the last batch fails
    with pytest.raises(psycopg.Error):
        write_vectors(conn, vectors, batch_size=len(ids) - 1)
    assert _stored(conn, ids[0]) is not None
    assert _stored(conn, ids[-1]) is None


@pytest.mark.db
def test_ids_must_match_the_database_exactly(conn):
    load_fixtures(conn, [FIXTURE])
    ids = _ids(conn)
    assert check_ids(conn, set(ids)) == len(ids)
    with pytest.raises(LoadError, match="missing"):
        check_ids(conn, set(ids[1:]))
    with pytest.raises(LoadError, match="not in the database"):
        check_ids(conn, set(ids) | {"nowhere:s1"})


@pytest.mark.db
def test_the_column_must_be_the_models_dimension(conn):
    check_column(conn)
    conn.execute("ALTER TABLE section_text ALTER COLUMN embedding TYPE vector(3)")
    with pytest.raises(LoadError, match="0002"):
        check_column(conn)


def _connect_to(conn, seen):
    def fake(**kw):
        seen.append(kw)
        return _Kept(conn)
    return fake


class _Kept:
    """The test connection, kept open when the command closes it."""

    def __init__(self, conn):
        self._conn = conn

    def __getattr__(self, name):
        return getattr(self._conn, name)

    def close(self):
        pass


@pytest.mark.db
def test_command_writes_then_reports_nothing_to_do(conn, tmp_path, monkeypatch, capsys):
    load_fixtures(conn, [FIXTURE])
    ids = _ids(conn)
    path = tmp_path / "v.jsonl"
    digest = _write_file(path, _vectors(ids))
    seen = []
    monkeypatch.setattr(cli, "connect", _connect_to(conn, seen))
    assert cli.main(["--embeddings", str(path), "--sha256", digest]) == 0
    # autocommit is what makes each batch's conn.transaction() a real commit (pass 1 on #207)
    assert seen == [{"autocommit": True}]
    first = capsys.readouterr().out
    assert f"{len(ids)} provisions match the database" in first
    assert f"wrote {len(ids)}, already stored 0" in first
    assert cli.main(["--embeddings", str(path), "--sha256", digest.upper()]) == 0
    assert f"wrote 0, already stored {len(ids)}" in capsys.readouterr().out


@pytest.mark.db
def test_command_refuses_a_different_corpus_and_writes_nothing(conn, tmp_path, monkeypatch, capsys):
    load_fixtures(conn, [FIXTURE])
    ids = _ids(conn)
    path = tmp_path / "v.jsonl"
    digest = _write_file(path, _vectors(ids[1:]))
    seen = []
    monkeypatch.setattr(cli, "connect", _connect_to(conn, seen))
    assert cli.main(["--embeddings", str(path), "--sha256", digest]) == 1
    assert "missing" in capsys.readouterr().err
    assert all(_stored(conn, sid) is None for sid in ids)
    assert seen == [{"autocommit": True}]


def test_a_wrong_hash_is_refused_before_connecting(tmp_path, monkeypatch, capsys):
    path = tmp_path / "v.jsonl"
    _write_file(path, {"x:s1": [0.1] * DIMENSION})

    def no_connect(**kw):
        raise AssertionError("connected before the hash was checked")

    monkeypatch.setattr(cli, "connect", no_connect)
    assert cli.main(["--embeddings", str(path), "--sha256", "0" * 64]) == 1
    assert "sha256" in capsys.readouterr().err


def test_the_connection_string_is_never_printed(tmp_path, monkeypatch, capsys):
    path = tmp_path / "v.jsonl"
    digest = _write_file(path, {"x:s1": [0.1] * DIMENSION})
    secret = "postgresql://owner:PWSCAN6610@db.example.invalid:5432/postgres"  # marker, not a credential
    monkeypatch.setenv("JRAG_DATABASE_URL", secret)

    class _Fails:
        def execute(self, *a, **kw):
            raise psycopg.OperationalError(f"connection to {secret} failed")

        def close(self):
            pass

    monkeypatch.setattr(cli, "connect", lambda **kw: _Fails())
    assert cli.main(["--embeddings", str(path), "--sha256", digest]) == 1
    out = capsys.readouterr()
    assert "PWSCAN6610" not in out.out + out.err and "example.invalid" not in out.out + out.err
    assert "OperationalError" in out.err


def test_a_missing_file_is_an_input_error(tmp_path, capsys):
    assert cli.main(["--embeddings", str(tmp_path / "none.jsonl"), "--sha256", "0" * 64]) == 2
    assert "error" in capsys.readouterr().err


@pytest.mark.db
def test_command_refuses_a_wrong_column_before_writing(conn, tmp_path, monkeypatch, capsys):
    load_fixtures(conn, [FIXTURE])
    ids = _ids(conn)
    conn.execute("ALTER TABLE section_text ALTER COLUMN embedding TYPE vector(3)")
    path = tmp_path / "v.jsonl"
    digest = _write_file(path, _vectors(ids))
    monkeypatch.setattr(cli, "connect", _connect_to(conn, []))
    assert cli.main(["--embeddings", str(path), "--sha256", digest]) == 1
    assert "0002" in capsys.readouterr().err
    assert conn.execute("SELECT count(*) FROM section_text WHERE embedding IS NOT NULL").fetchone()[0] == 0


class _Column:
    def __init__(self, found):
        self._found = found

    def execute(self, *a):
        return self

    def fetchone(self):
        return (self._found,)


@pytest.mark.parametrize("found", ["vector(1536)", "public.vector(1536)"])
def test_the_models_column_passes(found):
    check_column(_Column(found))


@pytest.mark.parametrize("found", ["halfvec(1536)", "sparsevec(1536)", "public.halfvec(1536)", "vector"])
def test_a_column_of_another_type_is_refused(found):
    with pytest.raises(LoadError, match="0002"):
        check_column(_Column(found))


def test_a_repeated_row_is_refused(tmp_path, capsys):
    path = tmp_path / "v.jsonl"
    row = json.dumps({"section_id": "x:s1", "lang": "en", "model": MODEL, "embedding": [0.1] * DIMENSION})
    path.write_text(row + "\n" + row + "\n", encoding="utf-8")
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    assert cli.main(["--embeddings", str(path), "--sha256", digest]) == 2
    assert "x:s1" in capsys.readouterr().err


def test_a_row_without_a_field_is_an_input_error(tmp_path, capsys):
    path = tmp_path / "v.jsonl"
    path.write_text(json.dumps({"section_id": "x:s1", "model": MODEL, "embedding": [0.1] * DIMENSION}) + "\n",
                    encoding="utf-8")
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    assert cli.main(["--embeddings", str(path), "--sha256", digest]) == 2
    assert "missing field 'lang'" in capsys.readouterr().err


def test_a_file_that_cannot_be_read_is_an_input_error(tmp_path, monkeypatch, capsys):
    path = tmp_path / "v.jsonl"
    _write_file(path, {"x:s1": [0.1] * DIMENSION})

    def locked(_path):
        raise PermissionError("locked")

    monkeypatch.setattr(cli, "_sha256", locked)
    assert cli.main(["--embeddings", str(path), "--sha256", "0" * 64]) == 2
    assert "could not read" in capsys.readouterr().err


def test_the_hash_is_read_with_spaces_trimmed(tmp_path, monkeypatch):
    path = tmp_path / "v.jsonl"
    digest = _write_file(path, {"x:s1": [0.1] * DIMENSION})
    monkeypatch.setattr(cli, "connect", lambda **kw: (_ for _ in ()).throw(AssertionError("connected")))
    with pytest.raises(AssertionError, match="connected"):
        cli.main(["--embeddings", str(path), "--sha256", f"  {digest.upper()} "])


def test_the_connection_error_text_lives_in_dbconnect():
    from jurisengine.dbconnect import describe_error

    assert describe_error(psycopg.OperationalError("postgresql://u:pw@h/db")) ==         "database connection error (OperationalError)"


@pytest.mark.parametrize("line", ["[]", "1", "null",
                                  json.dumps({"section_id": None, "lang": "en", "model": MODEL,
                                              "embedding": [0.1] * DIMENSION})])
def test_a_line_that_is_not_a_vector_row_is_an_input_error(tmp_path, capsys, line):
    path = tmp_path / "v.jsonl"
    path.write_text(line + "\n", encoding="utf-8")
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    assert cli.main(["--embeddings", str(path), "--sha256", digest]) == 2
    assert "line 1" in capsys.readouterr().err
