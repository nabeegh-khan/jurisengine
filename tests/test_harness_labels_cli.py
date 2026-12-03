"""python -m jurisengine.harness --labels DIR (DESIGN 6.4)."""
from pathlib import Path

import pytest

from jurisengine.harness.__main__ import main

ROOT = Path(__file__).resolve().parents[1]
BASE = ["--fixtures", str(ROOT / "data" / "corpus"), "--seed", str(ROOT / "data" / "seed"),
        "--questions", str(ROOT / "data" / "regression"),
        "--run", str(ROOT / "data" / "eval_runs" / "2026-11-13-baseline" / "regression-run.jsonl")]


def test_bad_labels_row_exits_2_with_one_error_line(tmp_path, capsys):
    d = tmp_path / "labels"
    d.mkdir()
    (d / "item.csv").write_text("question_id,category,gold_claim,accepted_sections,as_of\n"
                                "fp01,nonsense,x,,\n", encoding="utf-8")
    (d / "premise.csv").write_text("question_id,premise,twin_id,steps\n", encoding="utf-8")
    assert main(BASE + ["--labels", str(d)]) == 2
    err = capsys.readouterr().err.strip().splitlines()
    assert len(err) == 1 and err[0].startswith("error: ") and "item.csv line 2" in err[0]


def test_baseline_run_with_labels_prints_the_6_4_lines(capsys):
    code = main(BASE + ["--labels", str(ROOT / "data" / "labels" / "regression")])
    out = capsys.readouterr().out
    assert code in (0, 1)
    assert "SKIP groundedness" not in out
    for metric in ("hallucination_claim_strict", "hallucination_answer_standard",
                   "hallucination_severity", "citation_recall", "citation_precision",
                   "selective_risk overall: answered=", "refusal_f1", "false_premise_precision",
                   "true_premise_identification", "jurisdiction_bleed overall"):
        assert metric in out, metric
    assert "SKIP error_replay_detection overall: no replay file" in out
    # the baseline pipeline has no premise check: zero flags is a finding, not an empty label set
    assert "SKIP false_premise_precision overall: no premise flags" in out
    # every share line under --labels carries a 95% interval
    assert any(l.startswith("PASS refusal_precision") or l.startswith("FAIL refusal_precision")
               for l in out.splitlines() if l.rstrip().endswith("]"))


def test_without_labels_output_is_unchanged(capsys):
    main(BASE)
    out = capsys.readouterr().out
    assert "SKIP groundedness overall: judge not implemented" in out
    assert "hallucination" not in out and "[" not in out


LABELS = ["--labels", str(ROOT / "data" / "labels" / "regression")]


def test_baseline_run_with_labels_passes(capsys):
    assert main(BASE + LABELS) == 0
    assert "PASS jurisdiction_bleed overall: 0" in capsys.readouterr().out


def test_bleed_failure_prints_fail_and_exits_1(monkeypatch, capsys):
    """Only the bleed gate is made to fail, so the exit code and the FAIL line come from it."""
    import jurisengine.harness.calibration as calibration
    monkeypatch.setattr(calibration, "jurisdiction_bleed", lambda ctx, results: (1, 30, {}))
    assert main(BASE + LABELS) == 1
    out = capsys.readouterr().out
    assert "FAIL jurisdiction_bleed overall: 1 (threshold 0, n=30) [" in out
    assert "PASS jurisdiction_bleed" not in out


def test_the_6_4_pair_does_not_reuse_the_coverage_name(capsys):
    main(BASE + ["--labels", str(ROOT / "data" / "labels" / "regression")])
    out = capsys.readouterr().out.splitlines()
    pair = [l for l in out if l.startswith("INFO selective_risk overall:")]
    assert len(pair) == 1 and "coverage" not in pair[0] and " risk=" in pair[0]
    assert not any("coverage_risk" in l or "coverage=" in l for l in out)
