"""DESIGN 6.5 (14 Nov 2026): every row states its process rule; rows from history are replays of the
recorded failure at the parent of their fix commit (checked when the rows were written; see EVAL)."""
import json
from pathlib import Path

from jurisengine.harness import error_log

ROOT = Path(__file__).resolve().parents[1]
LOG = ROOT / "data" / "errors" / "error_log.jsonl"


def rows():
    return [json.loads(line) for line in LOG.read_text(encoding="utf-8").splitlines() if line.strip()]


def test_every_row_has_a_process_rule_naming_a_design_section():
    for row in rows():
        rule = row["process_rule"]
        assert isinstance(rule, str) and "DESIGN" in rule, row["id"]


def test_a_row_without_a_process_rule_is_an_input_error(tmp_path):
    first = rows()[0]
    del first["process_rule"]
    path = tmp_path / "log.jsonl"
    path.write_text(json.dumps(first) + "\n", encoding="utf-8")
    import pytest
    with pytest.raises(error_log.InputError, match="process_rule"):
        error_log.load_rows(path)


def test_the_log_holds_25_rows_from_history():
    log = rows()
    assert len(log) == 25
    open_rows = [r for r in log if r["fix_commit"] is None]
    assert all(r["regression_test"] is None for r in open_rows)


def test_e025_is_fixed_by_the_non_compete_commit_of_150():
    # #150 merged to main 14 Nov (149cc03); on 15 Nov e025's strict xfail passed and CI went red
    e025 = next(r for r in rows() if r["id"] == "e025")
    assert e025["fix_commit"] == "609f207"
    assert e025["regression_test"] == (
        "tests/service/test_non_compete.py::test_ontario_answers_with_the_prohibition_and_both_exceptions_quoted")
    assert "open" not in e025["process_rule"]


def test_every_regression_test_names_a_test_that_exists():
    # verifier pass 1 on #162: two names did not resolve
    import re
    for row in rows():
        if row["regression_test"] is None:
            continue
        path, name = row["regression_test"].split("::")
        text = (ROOT / path).read_text(encoding="utf-8")
        assert re.search(rf"^def {re.escape(name)}\(", text, re.M), row["id"]


def test_every_fix_commit_is_on_main_where_history_is_available():
    # verifier pass 1 on #162: a fix commit from before a rebase was not on main (DESIGN 6.5)
    import subprocess
    import pytest
    probe = subprocess.run(["git", "rev-parse", "--verify", "-q", "origin/main"], cwd=ROOT, capture_output=True)
    shallow = subprocess.run(["git", "rev-parse", "--is-shallow-repository"], cwd=ROOT, capture_output=True, text=True)
    if probe.returncode != 0 or shallow.stdout.strip() == "true":
        pytest.skip("no full history of origin/main in this checkout (CI checks out one commit)")
    for row in rows():
        if row["fix_commit"] is None:
            continue
        found = subprocess.run(["git", "merge-base", "--is-ancestor", row["fix_commit"], "origin/main"], cwd=ROOT)
        assert found.returncode == 0, (row["id"], row["fix_commit"])
