"""S1 saved batches, DESIGN 6.3: a malformed batch file is an input error with its line, exit 2."""
import json
from pathlib import Path

import pytest

from jurisengine.sim.fixture import read_batch
from jurisengine.sim.runner import main

ROOT = Path(__file__).resolve().parents[1]
CORPUS = [str(p) for p in sorted((ROOT / "data" / "corpus").glob("*.txt"))]
GOOD = {"case_id": "q01-paraphrase", "base_id": "q01", "kind": "paraphrase", "text": "Overtime?",
        "generator": "stub", "model": None}


def _line(**changes) -> str:
    row = {k: v for k, v in {**GOOD, **changes}.items() if v is not _DROP}
    return json.dumps(row)


_DROP = object()

BAD = {
    "non-string text": ([_line(text=42)], 1, "text"),
    "missing key": ([_line(), _line(case_id="q01-messy", kind=_DROP)], 2, "kind"),
    "invalid JSON": ([_line(), "{not json"], 2, "JSON"),
    "duplicate case_id": ([_line(), _line(text="again")], 2, "q01-paraphrase"),
    "unknown kind": ([_line(kind="sarcasm")], 1, "sarcasm"),
    "not an object": (["[1, 2]"], 1, "object"),
}


def _write(tmp_path, lines) -> Path:
    path = tmp_path / "batch.jsonl"
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


@pytest.mark.parametrize("case", sorted(BAD))
def test_read_batch_names_the_file_and_line(tmp_path, case):
    lines, line_no, what = BAD[case]
    path = _write(tmp_path, lines)
    with pytest.raises(ValueError) as error:
        read_batch(path)
    message = str(error.value)
    assert message.startswith(f"{path} line {line_no}: ")
    assert what in message


@pytest.mark.parametrize("case", sorted(BAD))
def test_runner_reports_a_bad_batch_and_exits_2_without_a_traceback(tmp_path, capsys, case):
    lines, line_no, _ = BAD[case]
    path = _write(tmp_path, lines)
    code = main(["--batch", str(path), "--fixtures", *CORPUS, "--seed", str(ROOT / "data" / "seed")])
    err = capsys.readouterr().err
    assert code == 2
    assert err.startswith(f"error: {path} line {line_no}: ")
    assert "Traceback" not in err


def test_blank_lines_are_skipped_but_counted(tmp_path):
    path = _write(tmp_path, [_line(), "", _line(text=7)])
    with pytest.raises(ValueError, match=r"line 3: "):
        read_batch(path)


# The runner's own input errors: no cases, an unknown base question, a path or bytes it cannot read.

SEED = ROOT / "data" / "seed"


def _main(path) -> int:
    return main(["--batch", str(path), "--fixtures", *CORPUS, "--seed", str(SEED)])


def test_a_batch_with_no_cases_is_an_input_error(tmp_path, capsys):
    path = _write(tmp_path, ["", "  "])
    assert _main(path) == 2
    err = capsys.readouterr().err
    assert err.startswith(f"error: {path}: ") and "no cases" in err


def test_an_unknown_base_id_names_the_line(tmp_path, capsys):
    path = _write(tmp_path, [_line(), _line(case_id="q99-paraphrase", base_id="q99")])
    assert _main(path) == 2
    assert capsys.readouterr().err.startswith(f"error: {path} line 2: unknown base_id q99")


def test_a_directory_given_as_the_batch_is_an_input_error(tmp_path, capsys):
    assert _main(tmp_path) == 2
    err = capsys.readouterr().err
    assert err.startswith(f"error: {tmp_path}: ") and "Traceback" not in err


def test_invalid_utf8_names_the_line(tmp_path, capsys):
    path = tmp_path / "batch.jsonl"
    path.write_bytes(_line().encode() + b"\n" + b'{"text": "\xff"}\n')
    assert _main(path) == 2
    assert capsys.readouterr().err.startswith(f"error: {path} line 2: not valid UTF-8")


def test_a_byte_order_mark_is_accepted_like_the_other_readers(tmp_path):
    path = tmp_path / "batch.jsonl"
    path.write_bytes(b"\xef\xbb\xbf" + _line().encode() + b"\n")
    assert [v.case_id for v in read_batch(path)] == ["q01-paraphrase"]


def test_an_internal_key_error_is_not_reported_as_an_input_error(tmp_path, monkeypatch):
    from jurisengine.sim import runner

    def broken(*args, **kwargs):
        raise KeyError("internal")

    monkeypatch.setattr(runner, "run_batch", broken)
    with pytest.raises(KeyError):
        _main(_write(tmp_path, [_line()]))
