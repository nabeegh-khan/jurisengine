"""S1 saved batches, DESIGN 6.3: the committed stub batches are reproducible byte for byte."""
import subprocess
from pathlib import Path

import pytest

from jurisengine.sim.generate import main

ROOT = Path(__file__).resolve().parents[1]
BATCHES = {"eval-stub.jsonl": ROOT / "data" / "seed", "probes-stub.jsonl": ROOT / "data" / "probes"}


@pytest.mark.parametrize("name", sorted(BATCHES))
def test_the_generate_command_reproduces_the_committed_batch(tmp_path, name):
    out = tmp_path / name
    assert main(["--questions", str(BATCHES[name]), "--out", str(out)]) == 0
    assert out.read_bytes() == (ROOT / "data" / "sim" / name).read_bytes()


def test_a_missing_question_set_is_an_input_error(tmp_path, capsys):
    assert main(["--questions", str(tmp_path / "nowhere"), "--out", str(tmp_path / "b.jsonl")]) == 2
    assert capsys.readouterr().err.startswith("error: ")
    assert not (tmp_path / "b.jsonl").exists()


@pytest.mark.parametrize("name", sorted(BATCHES))
def test_sim_batches_check_out_with_lf_line_endings(name):
    out = subprocess.run(["git", "check-attr", "eol", f"data/sim/{name}"], cwd=ROOT,
                         capture_output=True, text=True, check=True)
    assert out.stdout.strip().endswith("eol: lf")


def test_an_out_path_that_is_a_directory_is_an_input_error(tmp_path, capsys):
    assert main(["--questions", str(BATCHES["eval-stub.jsonl"]), "--out", str(tmp_path)]) == 2
    assert capsys.readouterr().err.startswith("error: ")


def test_a_question_with_empty_text_is_an_input_error(tmp_path, capsys):
    qdir = tmp_path / "q"
    qdir.mkdir()
    (qdir / "question.csv").write_text(
        "id,text,person_id,employer_id,jurisdiction,expected,expected_reason\n"
        "q1,,,,CA-ON,answer,\n", encoding="utf-8")
    assert main(["--questions", str(qdir), "--out", str(tmp_path / "b.jsonl")]) == 2
    err = capsys.readouterr().err
    assert err.startswith("error: ") and "q1" in err


def test_a_short_question_row_is_an_input_error(tmp_path, capsys):
    qdir = tmp_path / "q"
    qdir.mkdir()
    (qdir / "question.csv").write_text(
        "id,text,person_id,employer_id,jurisdiction,expected,expected_reason\n"
        "q1\n", encoding="utf-8")
    assert main(["--questions", str(qdir), "--out", str(tmp_path / "b.jsonl")]) == 2
    err = capsys.readouterr().err
    assert err.startswith("error: ") and "q1" in err
    assert not (tmp_path / "b.jsonl").exists()
