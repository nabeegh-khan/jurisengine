"""Run-file line endings and citation shapes (DESIGN 6.1, #37)."""
import json

import pytest

from jurisengine.harness.runfile import RunFileError, read_run

GOOD = {"question_id": "q1", "as_of": "2026-11-12", "response": {"citations": []}}


def test_crlf_lines_parse_and_errors_name_the_right_line(tmp_path):
    run = tmp_path / "run.jsonl"
    run.write_bytes((json.dumps(GOOD) + "\r\n" + json.dumps(GOOD) + "\r\nnot json\r\n").encode())
    with pytest.raises(RunFileError, match="line 3"):
        read_run(run)
    run.write_bytes((json.dumps(GOOD) + "\r\n").encode())
    assert read_run(run)[0]["question_id"] == "q1"


def test_a_bare_carriage_return_also_ends_a_line(tmp_path):
    # Text-mode reading turns CR LF and a bare CR into LF before the split (DESIGN 6.1).
    run = tmp_path / "run.jsonl"
    run.write_bytes((json.dumps(GOOD) + "\r" + json.dumps(GOOD) + "\n").encode())
    assert len(read_run(run)) == 2


def test_an_empty_section_id_is_an_input_error(tmp_path):
    run = tmp_path / "run.jsonl"
    bad = dict(GOOD, response={"citations": [{"section_id": "", "citation": "x"}]})
    run.write_text(json.dumps(bad) + "\n", encoding="utf-8")
    with pytest.raises(RunFileError, match="section_id"):
        read_run(run)
