"""--questions DIR: a question set apart from the seed's (DESIGN 5.3 rule 5)."""
import json
from pathlib import Path

import pytest

from jurisengine.checks.__main__ import main as checks_main
from jurisengine.checks.seed import SeedError
from jurisengine.harness.__main__ import main as harness_main
from jurisengine.snapshot import QUESTION_TABLES, build_snapshot

FIXTURE = Path(__file__).parent / "fixtures" / "sample_act.txt"
HEADER = "id,text,lang,tier,person_id,employer_id,jurisdiction,topic,expected,expected_reason,probe_pair\n"


def make(tmp_path):
    corpus, seed, probes = tmp_path / "corpus", tmp_path / "seed", tmp_path / "probes"
    for d in (corpus, seed, probes):
        d.mkdir()
    (corpus / "sample_act.txt").write_text(FIXTURE.read_text(encoding="utf-8"), encoding="utf-8")
    (seed / "question.csv").write_text(HEADER + "q1,Q?,en,1,,,CA-ON,overtime,answer,,\n", encoding="utf-8")
    (seed / "question_section.csv").write_text(
        "question_id,jurisdiction,section_id\nq1,CA-ON,test-act:s2(1)\n", encoding="utf-8")
    (seed / "error_case.csv").write_text(
        "id,instrument_id,question_id,wrong_value,correct_value,failure_class\n"
        "err1,test-act,q1,40,44,wrong_threshold\n", encoding="utf-8")
    body = "".join(f"pr{i},P?,en,1,,,CA-ON,overtime,answer,,pp{i}\n" for i in range(10))
    (probes / "question.csv").write_text(HEADER + body, encoding="utf-8")
    (probes / "question_section.csv").write_text(
        "question_id,jurisdiction,section_id\n"
        + "".join(f"pr{i},CA-ON,test-act:s2(1)\n" for i in range(10)), encoding="utf-8")
    return corpus, seed, probes


def test_questions_dir_replaces_the_question_tables_and_drops_error_cases(tmp_path):
    corpus, seed, probes = make(tmp_path)
    snap = build_snapshot(corpus, seed, questions=probes)
    assert [q["id"] for q in snap["question"]] == [f"pr{i}" for i in range(10)]
    assert {r["question_id"] for r in snap["question_section"]} == {f"pr{i}" for i in range(10)}
    assert snap["question_scope"] == [] and snap["error_case"] == []


def test_without_questions_dir_the_seed_questions_stay(tmp_path):
    corpus, seed, _ = make(tmp_path)
    snap = build_snapshot(corpus, seed)
    assert [q["id"] for q in snap["question"]] == ["q1"] and len(snap["error_case"]) == 1


def test_questions_dir_holds_only_question_tables(tmp_path):
    corpus, seed, probes = make(tmp_path)
    (probes / "person.csv").write_text("id\np9\n", encoding="utf-8")
    with pytest.raises(SeedError, match="person.csv"):
        build_snapshot(corpus, seed, questions=probes)
    assert set(QUESTION_TABLES) == {"question", "question_section", "question_scope"}


def test_harness_scores_the_probe_set(tmp_path, capsys):
    corpus, seed, probes = make(tmp_path)
    run = tmp_path / "run.jsonl"
    run.write_text("".join(json.dumps({
        "question_id": f"pr{i}", "as_of": "2026-11-12",
        "response": {"status": "answer", "jurisdiction": "CA-ON", "text": "Overtime.",
                     "citations": [{"section_id": "test-act:s2(1)", "citation": "SWHA, s. 2(1)"}],
                     "scope_refs": [], "clarify": [], "reason_code": None, "trace_id": "t"}}) + "\n"
        for i in range(10)), encoding="utf-8")
    args = ["--run", str(run), "--fixtures", str(corpus), "--seed", str(seed),
            "--questions", str(probes)]
    assert harness_main(args) == 0
    out = capsys.readouterr().out
    assert "PASS run_completeness overall: 0 (threshold 0, n=10)" in out
    assert "SKIP error_replay overall" in out


def test_checks_accept_a_questions_dir(tmp_path, capsys):
    corpus, seed, probes = make(tmp_path)
    loc = tmp_path / "locales"
    loc.mkdir()
    real = Path(__file__).parents[1] / "locales" / "en.json"
    (loc / "en.json").write_text(real.read_text(encoding="utf-8"), encoding="utf-8")
    args = ["--fixtures", str(corpus), "--seed", str(seed), "--locales", str(loc),
            "--as-of", "2026-11-12", "--questions", str(probes)]
    assert checks_main(args) == 0
    assert "PASS check_questions" in capsys.readouterr().out
    # A probe naming an unknown expected section fails check_questions: the probes were read.
    with (probes / "question_section.csv").open("a", encoding="utf-8") as f:
        f.write("pr0,CA-ON,test-act:s99\n")
    assert checks_main(args) == 1
    assert "FAIL check_questions" in capsys.readouterr().out
