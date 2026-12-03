"""Integrity checks on rows read from Postgres (DESIGN 4, database mode, #25)."""
import json
from datetime import date

import pytest

from jurisengine.checks import __main__ as checks_cli
from jurisengine.checks.db import read_db_snapshot
from jurisengine.checks.report import run_checks
from jurisengine.load import load_all
from jurisengine.reference import REASON_CODES
from jurisengine.snapshot import build_snapshot
from test_load import FIXTURE, seed_dir

pytestmark = pytest.mark.db
AS_OF = date(2026, 11, 12)
LOCALES = {"en": {f"reason.{c}": c for c in REASON_CODES}}


class _KeepOpen:
    """The test's connection, whose close() leaves the rolled-back transaction alone."""
    def __init__(self, conn):
        self._conn = conn

    def cursor(self, **kw):
        return self._conn.cursor(**kw)

    def close(self):
        pass


def loaded(conn, tmp_path):
    seed = seed_dir(tmp_path)
    load_all(conn, [FIXTURE], seed)
    return seed


def test_database_and_files_give_the_same_report(conn, tmp_path):
    seed = loaded(conn, tmp_path)
    from_files = run_checks(build_snapshot(FIXTURE.parent, seed), LOCALES, AS_OF)
    from_db = run_checks(read_db_snapshot(conn), LOCALES, AS_OF)
    assert from_db == from_files


def test_database_snapshot_has_the_seed_reader_types(conn, tmp_path):
    loaded(conn, tmp_path)
    snap = read_db_snapshot(conn)
    event = snap["employment_event"][0]
    assert isinstance(event["effective_from"], date) and event["federal_work"] is False
    assert {r["code"] for r in snap["reason_code"]} == set(REASON_CODES)
    assert "section_text" not in snap


def test_a_problem_only_in_the_database_is_reported(conn, tmp_path):
    loaded(conn, tmp_path)
    conn.execute("DELETE FROM topic_cell_section")
    lines, ok = run_checks(read_db_snapshot(conn), LOCALES, AS_OF)
    assert not ok
    assert "FAIL check_cells: 1 problem" in lines


def test_cli_reads_the_database(conn, tmp_path, capsys, monkeypatch):
    seed = loaded(conn, tmp_path)
    loc = tmp_path / "locales"
    loc.mkdir()
    (loc / "en.json").write_text(json.dumps(LOCALES["en"]), encoding="utf-8")
    seen = []
    monkeypatch.setenv("JRAG_DATABASE_URL", "postgresql://from-the-environment")
    monkeypatch.setattr(checks_cli, "open_database", lambda: seen.append(1) or _KeepOpen(conn))
    code = checks_cli.main(["--database", "--locales", str(loc), "--as-of", "2026-11-12"])
    assert seen == [1]
    expected, ok = run_checks(build_snapshot(FIXTURE.parent, seed), LOCALES, AS_OF)
    assert capsys.readouterr().out.splitlines() == expected
    assert code == (0 if ok else 1)


def test_report_is_the_same_with_several_problems_in_one_check(conn, tmp_path):
    seed = seed_dir(tmp_path)
    (seed / "topic_cell.csv").write_text(
        "topic,jurisdiction,status\n"
        "overtime,CA-ON,confirmed\n"
        "zz_last,CA-ON,confirmed\n"
        "aa_first,CA-ON,confirmed\n", encoding="utf-8")
    load_all(conn, [FIXTURE], seed)
    from_files = run_checks(build_snapshot(FIXTURE.parent, seed), LOCALES, AS_OF)
    from_db = run_checks(read_db_snapshot(conn), LOCALES, AS_OF)
    assert from_files[0][0] == "FAIL check_cells: 2 problems"
    assert from_db == from_files
