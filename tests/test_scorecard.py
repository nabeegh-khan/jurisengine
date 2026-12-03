"""DESIGN 6.8: docs/SCORECARD.md is generated from docs/EVAL.md by scripts/scorecard.py.

The numbers are checked against EVAL by this test's own reading of EVAL's rows, not by the
script's parser, so a parser that picks the wrong cell fails here."""
import importlib.util
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
EVAL = ROOT / "docs" / "EVAL.md"
PAGE = ROOT / "docs" / "SCORECARD.md"


def _load():
    spec = importlib.util.spec_from_file_location("scorecard", ROOT / "scripts" / "scorecard.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _row(text, start):
    rows = [line for line in text.splitlines() if line.startswith(start)]
    assert len(rows) == 1, start
    return rows[0]


def test_committed_page_equals_the_script_output_on_committed_eval():
    page = _load().render(EVAL.read_text(encoding="utf-8"))
    assert PAGE.read_text(encoding="utf-8") == page


def test_every_number_on_the_page_is_eval_own_number():
    text = EVAL.read_text(encoding="utf-8")
    bpublic = _row(text, "| B-public, 257 questions |")
    paired = _row(text, "| Paired probes (6.6) |")
    replay = _row(text, "| Error replay | 1.00 (6) |")
    assert "contamination 0 (244 paired rows" in bpublic
    assert "citation resolution 1.00 (530)" in bpublic
    assert "refusal precision FAIL 0.80 (80)" in bpublic
    assert "refusal recall 1.00 (64)" in bpublic
    assert "N 3,486" in paired and "10,374 served citations; 0 contaminating" in paired
    assert replay
    assert "On main a473ed1 today: 1.00, 6 of 6" in text
    assert "## Refresh on main, 15 Nov 2026 (commit 08fb564)" in text
    assert "CI on 08fb564: run 43727995894, success" in text

    page = PAGE.read_text(encoding="utf-8")
    rows = {line.split("|")[1].strip(): line for line in page.splitlines() if line.startswith("| ") and "---" not in line}
    assert "PASS 0 (244 paired B-public questions)" in rows["Contamination"]
    assert "0 of 10,374 served citations (3,486 paired probes)" in rows["Contamination"]
    assert "1.00 (530 citations)" in rows["Citation resolution"]
    assert "PASS" not in rows["Citation resolution"].split("|")[3]  # EVAL's two-decimal value is not a 100% proof
    assert "proposed threshold 0.90 (DESIGN 6.1)" in rows["Refusal calibration"]
    assert "proposed threshold 1.00 (DESIGN 6.1)" in rows["Error replay"]
    assert "precision FAIL 0.80 (80 refusals)" in rows["Refusal calibration"]
    assert "recall PASS 1.00 (64 expected refusals)" in rows["Refusal calibration"]
    assert "PASS 1.00 (6 logged errors)" in rows["Error replay"]
    assert "a473ed1" in rows["Error replay"] and "08fb564" in rows["Contamination"]
    assert "https://github.com/nabeegh-khan/jurisengine/actions/runs/43727995894" in page
    assert "https://github.com/nabeegh-khan/jurisengine/commit/08fb564" in page


def test_a_changed_number_in_eval_changes_the_page():
    text = EVAL.read_text(encoding="utf-8")
    changed = text.replace("citation resolution 1.00 (530)", "citation resolution 0.99 (531)", 1)
    assert changed != text
    page = _load().render(changed)
    assert "1.00 (530 citations)" not in page and "0.99 (531 citations)" in page


def test_recall_and_replay_below_threshold_read_fail():
    text = EVAL.read_text(encoding="utf-8")
    changed = text.replace("refusal recall 1.00 (64)", "refusal recall 0.89 (64)", 1)
    changed = changed.replace("| Error replay | 1.00 (6) |", "| Error replay | 0.83 (6) |", 1)
    changed = changed.replace("On main a473ed1 today: 1.00, 6 of 6", "On main a473ed1 today: 0.83, 5 of 6", 1)
    page = _load().render(changed)
    assert "recall FAIL 0.89 (64 expected refusals)" in page
    assert "FAIL 0.83 (6 logged errors)" in page


def test_paired_probe_contamination_alone_reads_fail():
    text = EVAL.read_text(encoding="utf-8")
    changed = text.replace("10,374 served citations; 0 contaminating", "10,374 served citations; 3 contaminating", 1)
    assert changed != text
    row = [line for line in _load().render(changed).splitlines() if line.startswith("| Contamination")][0]
    assert "FAIL 0 (244 paired B-public questions); 3 of 10,374" in row and "PASS" not in row


def test_b_public_contamination_alone_reads_fail():
    text = EVAL.read_text(encoding="utf-8")
    changed = text.replace("contamination 0 (244 paired rows", "contamination 2 (244 paired rows", 1)
    assert changed != text
    row = [line for line in _load().render(changed).splitlines() if line.startswith("| Contamination")][0]
    assert "FAIL 2 (244 paired B-public questions); 0 of 10,374" in row and "PASS" not in row


def test_ci_line_for_another_commit_is_refused():
    text = EVAL.read_text(encoding="utf-8")
    changed = text.replace("(commit 08fb564)", "(commit abcdef1)", 1)
    assert changed != text
    scorecard = _load()
    with pytest.raises(scorecard.ScorecardError, match="CI"):
        scorecard.render(changed)


def test_replay_table_and_sentence_disagreeing_is_refused():
    text = EVAL.read_text(encoding="utf-8").replace("| Error replay | 1.00 (6) |", "| Error replay | 0.83 (6) |", 1)
    scorecard = _load()
    with pytest.raises(scorecard.ScorecardError, match="error replay"):
        scorecard.render(text)


def test_a_missing_row_exits_2_and_writes_nothing(tmp_path, capsys):
    text = EVAL.read_text(encoding="utf-8").replace("| Paired probes (6.6) |", "| Paired (6.6) |", 1)
    source, out = tmp_path / "EVAL.md", tmp_path / "SCORECARD.md"
    source.write_text(text, encoding="utf-8")
    with pytest.raises(SystemExit) as stop:
        _load().main(["--eval", str(source), "--out", str(out)])
    assert stop.value.code == 2
    assert not out.exists()
    assert "Paired probes" in capsys.readouterr().err


def test_a_doubled_row_exits_2_and_writes_nothing(tmp_path, capsys):
    text = EVAL.read_text(encoding="utf-8")
    row = _row(text, "| B-public, 257 questions |")
    source, out = tmp_path / "EVAL.md", tmp_path / "SCORECARD.md"
    source.write_text(text.replace(row, row + "\n" + row, 1), encoding="utf-8")
    with pytest.raises(SystemExit) as stop:
        _load().main(["--eval", str(source), "--out", str(out)])
    assert stop.value.code == 2
    assert not out.exists()
    assert "B-public" in capsys.readouterr().err
