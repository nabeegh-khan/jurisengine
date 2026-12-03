"""python -m jurisengine.harness: run file + fixtures + seed (DESIGN 6.1)."""
import json
from pathlib import Path

import pytest

from jurisengine.harness.__main__ import main
from jurisengine.harness.runfile import RunFileError, completeness, read_run

FIXTURE = Path(__file__).parent / "fixtures" / "sample_act.txt"


def write_inputs(tmp_path, run_lines, n_questions=12):
    corpus, seed = tmp_path / "corpus", tmp_path / "seed"
    corpus.mkdir()
    seed.mkdir()
    (corpus / "sample_act.txt").write_text(FIXTURE.read_text(encoding="utf-8"), encoding="utf-8")
    header = "id,text,lang,tier,person_id,employer_id,jurisdiction,topic,expected,expected_reason,probe_pair\n"
    body = "".join(f"q{i},Q?,en,1,,,CA-ON,overtime,answer,,pair{i}\n" for i in range(n_questions))
    (seed / "question.csv").write_text(header + body, encoding="utf-8")
    (seed / "question_section.csv").write_text(
        "question_id,jurisdiction,section_id\n"
        + "".join(f"q{i},CA-ON,test-act:s2(1)\n" for i in range(n_questions)), encoding="utf-8")
    run = tmp_path / "run.jsonl"
    run.write_text("".join(json.dumps(line) + "\n" for line in run_lines), encoding="utf-8")
    return ["--run", str(run), "--fixtures", str(corpus), "--seed", str(seed)]


def answer(qid, sid="test-act:s2(1)", text="Overtime after the threshold."):
    return {"question_id": qid, "as_of": "2026-11-12",
            "response": {"status": "answer", "jurisdiction": "CA-ON", "text": text,
                         "citations": [{"section_id": sid, "citation": "SWHA, s. 2(1)"}],
                         "scope_refs": [], "reason_code": None, "trace_id": "t"}}


def test_clean_run_exits_zero(tmp_path, capsys):
    args = write_inputs(tmp_path, [answer(f"q{i}") for i in range(12)])
    assert main(args) == 0
    out = capsys.readouterr().out
    assert "PASS run_completeness overall: 0 (threshold 0, n=12)" in out
    assert "PASS contamination overall: 0 (threshold 0, n=12)" in out


def test_missing_result_fails_the_run(tmp_path, capsys):
    args = write_inputs(tmp_path, [answer(f"q{i}") for i in range(11)])
    assert main(args) == 1
    assert "FAIL run_completeness overall: 1 (threshold 0, n=12): missing q11" in capsys.readouterr().out


def test_completeness_reports_duplicates_and_unknowns():
    problems = completeness({"q1", "q2"}, ["q1", "q1", "q9"])
    assert problems == ["missing q2", "duplicated q1", "unknown q9"]


def test_bad_run_line_is_an_error(tmp_path):
    run = tmp_path / "run.jsonl"
    run.write_text('{"question_id": "q1", "as_of": "2026-13-01", "response": {}}\n', encoding="utf-8")
    try:
        read_run(run)
    except RunFileError as err:
        assert "line 1" in str(err)
    else:
        raise AssertionError("expected RunFileError")


def test_bad_run_file_is_an_input_error_without_traceback(tmp_path, capsys):
    args = write_inputs(tmp_path, [])
    Path(args[1]).write_text('{"question_id": "q1"}\n', encoding="utf-8")
    assert main(args) == 2
    err = capsys.readouterr().err
    assert err.startswith("error: ") and "line 1" in err and "Traceback" not in err


def test_question_id_must_be_a_string(tmp_path):
    run = tmp_path / "run.jsonl"
    run.write_text(json.dumps({"question_id": 5, "as_of": "2026-11-12", "response": {}}) + "\n",
                   encoding="utf-8")
    try:
        read_run(run)
    except RunFileError as err:
        assert "question_id" in str(err)
    else:
        raise AssertionError("an integer question_id was accepted")


@pytest.mark.parametrize("content", [b"\xff\xfe{}\n", None])
def test_unreadable_run_file_is_an_input_error(tmp_path, capsys, content):
    args = write_inputs(tmp_path, [])
    run = Path(args[1])
    if content is None:
        run.unlink()  # missing file
    else:
        run.write_bytes(content)
    assert main(args) == 2
    err = capsys.readouterr().err
    assert err.startswith("error: ") and err.count("\n") == 1 and "Traceback" not in err


def test_run_file_with_a_byte_order_mark_is_read(tmp_path, capsys):
    line = answer("q0")
    args = write_inputs(tmp_path, [])
    Path(args[1]).write_text("\ufeff" + json.dumps(line) + "\n", encoding="utf-8")
    assert main(args) == 1  # read fine; only q1..q11 are missing
    captured = capsys.readouterr()
    assert captured.err == "" and "missing q1," in captured.out and "missing q0" not in captured.out


@pytest.mark.parametrize("raw,message", [("5", "must be a JSON object"),
                                         ('{"as_of": "2026-11-12", "response": {}}', "missing key question_id")])
def test_run_line_errors_name_the_problem(tmp_path, raw, message):
    run = tmp_path / "run.jsonl"
    run.write_text(raw + "\n", encoding="utf-8")
    with pytest.raises(RunFileError, match=message):
        read_run(run)


@pytest.mark.parametrize("citations", [5, [5], [{"citation": "x"}], [{"section_id": 7}]])
def test_malformed_citations_are_an_input_error(tmp_path, citations):
    run = tmp_path / "run.jsonl"
    run.write_text(json.dumps({"question_id": "q1", "as_of": "2026-11-12",
                               "response": {"citations": citations}}) + "\n", encoding="utf-8")
    with pytest.raises(RunFileError, match="citations"):
        read_run(run)


def test_unknown_id_outside_the_console_code_page_prints_without_crashing(tmp_path):
    import os
    import subprocess
    import sys
    args = write_inputs(tmp_path, [dict(answer("q0"), question_id="zz✓")])
    env = dict(os.environ, PYTHONIOENCODING="cp1252")
    done = subprocess.run([sys.executable, "-m", "jurisengine.harness", *args],
                          capture_output=True, env=env, timeout=60)
    assert done.returncode == 1 and b"Traceback" not in done.stderr
    assert b"unknown zz" in done.stdout


def test_line_separator_inside_a_json_string_is_kept(tmp_path):
    run = tmp_path / "run.jsonl"
    line = {"question_id": "q1", "as_of": "2026-11-12", "response": {"text": "a\u2028b"}}
    run.write_text(json.dumps(line, ensure_ascii=False) + "\n", encoding="utf-8")
    assert read_run(run)[0]["response"]["text"] == "a\u2028b"
