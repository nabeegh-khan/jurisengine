"""Labels checked against the questions and the run before any report line (DESIGN 6.4)."""
import json
import shutil
from pathlib import Path

import pytest

from jurisengine.harness.__main__ import main

ROOT = Path(__file__).resolve().parents[1]
BASE = ["--fixtures", str(ROOT / "data" / "corpus"), "--seed", str(ROOT / "data" / "seed"),
        "--questions", str(ROOT / "data" / "regression"),
        "--run", str(ROOT / "data" / "eval_runs" / "2026-11-13-baseline" / "regression-run.jsonl")]


def labels_dir(tmp_path, append=None, replace=None, extra=None):
    """A copy of data/labels/regression with a row appended to, or a file replaced in, it."""
    d = tmp_path / "labels"
    shutil.copytree(ROOT / "data" / "labels" / "regression", d)
    for name, text in (append or {}).items():
        with (d / name).open("a", encoding="utf-8", newline="") as handle:
            handle.write(text)
    for name, text in (replace or {}).items():
        (d / name).write_text(text, encoding="utf-8", newline="")
    for name, text in (extra or {}).items():
        (d / name).write_text(text, encoding="utf-8", newline="")
    return d


def run_error(capsys, d):
    code = main(BASE + ["--labels", str(d)])
    captured = capsys.readouterr()
    assert code == 2
    assert captured.out.splitlines() == ["INFO adapter unnamed"]  # no report line printed
    err = captured.err.strip().splitlines()
    assert len(err) == 1 and err[0].startswith("error: ")
    return err[0]


def line_count(name):
    return len((ROOT / "data" / "labels" / "regression" / name).read_text(
        encoding="utf-8").splitlines())


def test_item_row_for_an_unknown_question(tmp_path, capsys):
    d = labels_dir(tmp_path, append={"item.csv": "zz99,standard,x,,\n"})
    err = run_error(capsys, d)
    assert f"item.csv line {line_count('item.csv') + 1}" in err and "zz99" in err


def test_premise_row_for_an_unknown_question(tmp_path, capsys):
    d = labels_dir(tmp_path, append={"premise.csv": "zz99,true,,1\n"})
    err = run_error(capsys, d)
    assert f"premise.csv line {line_count('premise.csv') + 1}" in err and "zz99" in err


def test_premise_twin_must_exist_with_the_opposite_premise(tmp_path, capsys):
    header = "question_id,premise,twin_id,steps\n"
    d = labels_dir(tmp_path, replace={"premise.csv": header + "fp01,false,tp01,1\ntp01,false,fp01,1\n"})
    assert "premise.csv line 2" in run_error(capsys, d)


def test_premise_twin_must_be_a_premise_row(tmp_path, capsys):
    header = "question_id,premise,twin_id,steps\n"
    d = labels_dir(tmp_path, replace={"premise.csv": header + "fp01,false,tp01,1\n"})
    assert "premise.csv line 2" in run_error(capsys, d)


def test_replay_line_for_an_unknown_question(tmp_path, capsys):
    line = {"error_id": "e1", "question_id": "zz99", "response": {"status": "refusal"}}
    d = labels_dir(tmp_path, extra={"replay_wrong.jsonl": json.dumps(line) + "\n"})
    err = run_error(capsys, d)
    assert "replay_wrong.jsonl line 1" in err and "zz99" in err


JUDGE = "question_id,claim_index,label\n"


@pytest.mark.parametrize("row", ["zz99,1,supported", "fp01,99,supported", "fp01,0,supported"])
def test_judge_row_must_name_a_quote_claim_of_the_answer(tmp_path, capsys, row):
    d = labels_dir(tmp_path, extra={"judge_label.csv": JUDGE + row + "\n"})
    assert "judge_label.csv line 2" in run_error(capsys, d)


def test_a_valid_judge_row_is_accepted(tmp_path, capsys):
    d = labels_dir(tmp_path, extra={"judge_label.csv": JUDGE + "fp01,1,neutral\n"})
    assert main(BASE + ["--labels", str(d)]) in (0, 1)
    assert capsys.readouterr().err == ""


def test_accepted_section_not_in_the_corpus(tmp_path, capsys):
    d = labels_dir(tmp_path, append={"item.csv": ""})
    text = (d / "item.csv").read_text(encoding="utf-8").replace(
        "on-esa-2000:s22(1),2026-11-12", "on-esa-2000:s999,2026-11-12", 1)
    (d / "item.csv").write_text(text, encoding="utf-8", newline="")
    err = run_error(capsys, d)
    assert "item.csv line 2" in err and "on-esa-2000:s999" in err


@pytest.mark.parametrize("row", ["zz99,1,supported", "fp01,99,supported", "fp01,0,supported"])
def test_hand_label_row_must_name_a_quote_claim_of_the_answer(tmp_path, capsys, row):
    d = labels_dir(tmp_path, extra={"claim_label.csv": JUDGE + row + "\n"})
    assert "claim_label.csv line 2" in run_error(capsys, d)


def test_premise_twins_must_point_at_each_other(tmp_path, capsys):
    header = "question_id,premise,twin_id,steps\n"
    rows = "fp01,false,tp01,1\ntp01,true,fp02,1\nfp02,false,tp02,1\ntp02,true,fp02,1\n"
    d = labels_dir(tmp_path, replace={"premise.csv": header + rows})
    assert "premise.csv line 2" in run_error(capsys, d)


def test_six_four_lines_carry_intervals(capsys):
    main(BASE + ["--labels", str(ROOT / "data" / "labels" / "regression")])
    out = capsys.readouterr().out.splitlines()
    for prefix in ("PASS citation_resolution overall", "INFO refusal_f1 overall",
                   "INFO hallucination_severity overall"):
        line = next(l for l in out if l.startswith(prefix))
        assert "[" in line, line
