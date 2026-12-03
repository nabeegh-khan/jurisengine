"""DESIGN 6.5: `python -m jurisengine.harness --error-log LOG --fixtures DIR --seed DIR`.
--error-log replaces --run (exactly one; both or neither exit 2); detection over all rows (INFO),
non-recurrence over fixed rows (the one gated line, exit 1 on FAIL), SKIP at n=0, an open-row
count, and INFO slices by cause and by outcome. The adapter is printed as memory."""
import json
from pathlib import Path

import pytest

from jurisengine.harness import error_log, error_log_report
from jurisengine.harness.__main__ import main
from jurisengine.harness.intervals import wilson

ROOT = Path(__file__).resolve().parents[1]
LOG = ROOT / "data" / "errors" / "error_log.jsonl"
DATA = ["--fixtures", str(ROOT / "data" / "corpus"), "--seed", str(ROOT / "data" / "seed")]
ROWS = [json.loads(line) for line in LOG.read_text(encoding="utf-8").splitlines() if line.strip()]
FIXED = [r for r in ROWS if r["fix_commit"]]
TWO = FIXED[:2]  # two committed fixed rows, with different ids, for the tests that build a log
assert len(TWO) == 2, "these tests need two fixed rows in data/errors/error_log.jsonl"


def _log(tmp_path, rows):
    path = tmp_path / "log.jsonl"
    path.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
    return path


def _open(row):
    return dict(row, fix_commit=None, regression_test=None)


def _usage_exit(argv):
    with pytest.raises(SystemExit) as stop:
        main(argv)
    return stop.value.code


def test_both_run_and_error_log_is_a_usage_error(tmp_path):
    run = tmp_path / "run.jsonl"
    run.write_text("", encoding="utf-8")
    assert _usage_exit(["--run", str(run), "--error-log", str(LOG), *DATA]) == 2


def test_neither_run_nor_error_log_is_a_usage_error():
    assert _usage_exit(DATA) == 2


@pytest.mark.parametrize("extra", [["--questions", "x"], ["--labels", "x"],
                                   ["--adapter", "postgres"]])
def test_run_only_options_with_error_log_are_a_usage_error(extra):
    assert _usage_exit(["--error-log", str(LOG), *DATA, *extra]) == 2


def test_the_committed_log_passes_with_every_line(capsys):
    assert main(["--error-log", str(LOG), *DATA]) == 0
    out = capsys.readouterr().out.splitlines()
    assert out[0] == "INFO adapter memory"
    assert out[1].startswith(f"INFO error_log_detection overall: 1.00 (n={len(ROWS)}) [")
    assert out[2].startswith(
        f"PASS error_log_nonrecurrence overall: 1.00 (threshold 1.00, n={len(FIXED)}) [")
    assert out[3] == f"INFO error_log_open overall: {len(ROWS) - len(FIXED)}"
    for row in ROWS:
        for part in (f"cause={row['cause']}", f"outcome={row['outcome']}"):
            assert any(line.startswith(f"INFO error_log_detection {part}: ") for line in out)
            assert any(line.startswith(f"INFO error_log_nonrecurrence {part}: ") for line in out)
    assert not any(line.startswith(("PASS", "FAIL")) for line in out[3:])  # slices never gate


def test_a_fixed_row_that_recurs_fails_with_exit_1(tmp_path, capsys, monkeypatch):
    monkeypatch.setattr(error_log_report, "replay", lambda row, ports: row["wrong"])
    assert main(["--error-log", str(_log(tmp_path, TWO)), *DATA]) == 1
    out = capsys.readouterr().out
    assert "FAIL error_log_nonrecurrence overall: 0.00 (threshold 1.00, n=2) [" in out


def test_replay_answers_over_the_ports_it_is_given(monkeypatch):
    seen = []
    real = error_log.answer
    monkeypatch.setattr(error_log, "answer",
                        lambda request, ports, locale: seen.append(ports) or real(
                            request, error_log._ports(), locale))
    error_log.replay(TWO[0], SENTINEL)
    assert seen == [SENTINEL]  # not the repository's default ports


def test_one_recurring_row_of_two_fails_the_overall_line(tmp_path, capsys, monkeypatch):
    first = TWO[0]["id"]
    real = error_log_report.replay
    monkeypatch.setattr(error_log_report, "replay",
                        lambda row, ports: row["wrong"] if row["id"] == first else real(row, ports))
    assert main(["--error-log", str(_log(tmp_path, TWO)), *DATA]) == 1
    assert "FAIL error_log_nonrecurrence overall: 0.50 (threshold 1.00, n=2) [" \
        in capsys.readouterr().out


def test_open_rows_are_counted_and_left_out_of_nonrecurrence(tmp_path, capsys, monkeypatch):
    replayed = []
    real = error_log_report.replay
    monkeypatch.setattr(error_log_report, "replay",
                        lambda row, ports: replayed.append(row["id"]) or real(row, ports))
    log = _log(tmp_path, [_open(TWO[0]), TWO[1]])
    assert main(["--error-log", str(log), *DATA]) == 0
    out = capsys.readouterr().out
    lines = out.splitlines()
    assert replayed == [TWO[1]["id"]]  # an open row is never replayed
    assert "INFO error_log_detection overall: 1.00 (n=2) [" in out  # open and fixed rows
    assert "PASS error_log_nonrecurrence overall: 1.00 (threshold 1.00, n=1) [" in out
    assert "INFO error_log_open overall: 1" in lines


def test_no_fixed_row_prints_skip_and_exits_zero(tmp_path, capsys):
    log = _log(tmp_path, [_open(r) for r in ROWS])
    assert main(["--error-log", str(log), *DATA]) == 0
    lines = capsys.readouterr().out.splitlines()
    assert "SKIP error_log_nonrecurrence overall: no fixed rows" in lines
    assert f"INFO error_log_open overall: {len(ROWS)}" in lines


def test_an_empty_log_prints_skip_for_both_numbers(tmp_path, capsys):
    assert main(["--error-log", str(_log(tmp_path, [])), *DATA]) == 0
    lines = capsys.readouterr().out.splitlines()
    assert "SKIP error_log_detection overall: no rows" in lines
    assert "SKIP error_log_nonrecurrence overall: no fixed rows" in lines
    assert "INFO error_log_open overall: 0" in lines


def test_a_slice_with_no_fixed_row_prints_skip(tmp_path, capsys):
    rows = [dict(_open(TWO[0]), cause="other"), dict(TWO[1], cause="ranking")]
    assert main(["--error-log", str(_log(tmp_path, rows)), *DATA]) == 0
    lines = capsys.readouterr().out.splitlines()
    assert "SKIP error_log_nonrecurrence cause=other: no fixed rows" in lines
    assert any(line.startswith("INFO error_log_detection cause=other: 1.00 (n=1) [")
               for line in lines)
    assert any(line.startswith("INFO error_log_nonrecurrence cause=ranking: 1.00 (n=1) [")
               for line in lines)


@pytest.mark.parametrize("recurring", [0, 1])
def test_the_gated_line_carries_the_wilson_interval(tmp_path, capsys, monkeypatch, recurring):
    ids = {r["id"] for r in TWO[:recurring]}
    real = error_log_report.replay
    monkeypatch.setattr(error_log_report, "replay",
                        lambda row, ports: row["wrong"] if row["id"] in ids else real(row, ports))
    main(["--error-log", str(_log(tmp_path, TWO)), *DATA])
    k = 2 - recurring
    lo, hi = wilson(k, 2)
    status = "PASS" if k == 2 else "FAIL"
    assert (f"{status} error_log_nonrecurrence overall: {k / 2:.2f} (threshold 1.00, n=2) "
            f"[{lo:.2f}, {hi:.2f}]") in capsys.readouterr().out.splitlines()


def test_a_row_the_scorer_passes_lowers_detection_without_gating(capsys, monkeypatch):
    real = error_log_report.is_right
    monkeypatch.setattr(error_log_report, "is_right",
                        lambda row, response: True if response is row["wrong"] else real(row, response))
    assert main(["--error-log", str(LOG), *DATA]) == 0
    assert f"INFO error_log_detection overall: 0.00 (n={len(ROWS)}) [" in capsys.readouterr().out


def test_a_log_input_error_exits_2_before_any_report_line(tmp_path, capsys):
    assert main(["--error-log", str(_log(tmp_path, [ROWS[0], ROWS[0]])), *DATA]) == 2
    captured = capsys.readouterr()
    assert "duplicate" in captured.err
    assert "error_log_" not in captured.out


def test_a_missing_log_file_exits_2(tmp_path, capsys):
    assert main(["--error-log", str(tmp_path / "absent.jsonl"), *DATA]) == 2
    assert "error:" in capsys.readouterr().err


@pytest.mark.parametrize("make", [lambda d: None, lambda d: d.mkdir()],
                         ids=["absent", "empty"])
def test_fixtures_with_no_statute_file_exit_2(tmp_path, capsys, make):
    corpus = tmp_path / "corpus"
    make(corpus)
    argv = ["--error-log", str(LOG), "--fixtures", str(corpus), "--seed", DATA[3]]
    assert main(argv) == 2
    captured = capsys.readouterr()
    assert "error:" in captured.err
    assert "error_log_" not in captured.out


def test_the_ports_come_from_the_fixtures_and_seed_given(tmp_path, monkeypatch, capsys):
    opened, received = [], []
    monkeypatch.setattr(error_log_report, "open_ports",
                        lambda *args: opened.append(args) or _Ports())
    monkeypatch.setattr(error_log_report, "replay",
                        lambda row, ports: received.append(ports) or row["wrong"])
    corpus, seed = tmp_path / "c", tmp_path / "s"
    assert main(["--error-log", str(LOG), "--fixtures", str(corpus), "--seed", str(seed)]) == 1
    assert opened == [("memory", corpus, seed, "en")]
    assert received and all(p is SENTINEL for p in received)  # those ports reach replay


SENTINEL = object()


class _Ports:
    def __enter__(self):
        return SENTINEL

    def __exit__(self, *exc):
        return False
