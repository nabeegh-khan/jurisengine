"""Inspection and run-file CLI (DESIGN section 5; harness run-file format agreed with step 6)."""
import json
from pathlib import Path

from jurisengine.service.cli import main
from test_memory_ports import FIXTURE, SEED


def setup(tmp_path: Path) -> tuple[Path, Path]:
    fixtures = tmp_path / "corpus"
    fixtures.mkdir()
    (fixtures / "on-test.txt").write_text(FIXTURE, encoding="utf-8")
    seed = tmp_path / "seed"
    seed.mkdir()
    for name, body in SEED.items():
        (seed / name).write_text(body, encoding="utf-8")
    (seed / "question.csv").write_text(
        "id,text,lang,tier,person_id,employer_id,jurisdiction,topic,expected,expected_reason,probe_pair\n"
        "q1,How many hours of overtime pay am I owed?,en,1,,,CA-ON,overtime_weekly,answer,,\n"
        "q2,How many hours of overtime pay am I owed?,en,1,p1,e1,CA-ON,overtime_weekly,answer,,\n"
        "q3,What about Quebec overtime pay hours?,en,1,,,CA-QC,overtime_weekly,refusal,NOT_COVERED,\n",
        encoding="utf-8")
    return fixtures, seed


def test_ask_prints_the_trace(tmp_path, capsys):
    fixtures, seed = setup(tmp_path)
    code = main(["ask", "--fixtures", str(fixtures), "--seed", str(seed), "--jurisdiction", "CA-ON",
                 "--as-of", "2026-11-12", "How many hours of overtime pay am I owed?"])
    out = capsys.readouterr().out
    assert code == 0
    assert out.splitlines()[0] == "status: answer  jurisdiction: CA-ON  reason: -"
    assert "  cite: TA, s. 22(1) [on-test:s22(1)]" in out


def test_run_writes_one_line_per_question_with_fixed_as_of(tmp_path):
    fixtures, seed = setup(tmp_path)
    out_file = tmp_path / "run.jsonl"
    code = main(["run", "--fixtures", str(fixtures), "--seed", str(seed), "--as-of", "2026-11-12",
                 "--out", str(out_file)])
    lines = [json.loads(line) for line in out_file.read_text(encoding="utf-8").splitlines()]
    assert code == 0
    assert [(r["question_id"], r["as_of"]) for r in lines] == [("q1", "2026-11-12"), ("q2", "2026-11-12"),
                                                               ("q3", "2026-11-12")]
    assert lines[0]["response"]["citations"] == [{"section_id": "on-test:s22(1)", "citation": "TA, s. 22(1)"}]
    assert lines[1]["response"]["jurisdiction"] == "CA-ON"
    assert lines[2]["response"]["reason_code"] == "NOT_COVERED"
    assert set(lines[0]["response"]) == {"status", "jurisdiction", "text", "citations", "scope_refs",
                                         "reason_code", "trace_id", "trace", "clarify", "caveats", "exemption_refs"}


def test_score_prints_one_line_per_question_and_a_total(tmp_path, capsys):
    fixtures, seed = setup(tmp_path)
    dev = tmp_path / "dev"
    dev.mkdir()
    (dev / "question.csv").write_text((seed / "question.csv").read_text(encoding="utf-8"), encoding="utf-8")
    (dev / "question_section.csv").write_text(
        "question_id,jurisdiction,section_id\nq1,CA-ON,on-test:s22(1)\nq2,CA-ON,on-test:s33(1)\n", encoding="utf-8")
    code = main(["score", "--fixtures", str(fixtures), "--seed", str(seed), "--questions", str(dev)])
    out = capsys.readouterr().out.splitlines()
    assert code == 0
    assert out[0].startswith("PASS q1 ") and out[1].startswith("FAIL q2 ") and out[2].startswith("PASS q3 ")
    assert out[-1] == "score 2/3"


def test_bad_paths_and_unknown_jurisdiction_exit_with_an_error(tmp_path, capsys):
    fixtures, seed = setup(tmp_path)
    assert main(["ask", "--fixtures", str(tmp_path / "nope"), "--seed", str(seed), "--jurisdiction", "CA-ON", "q"]) == 2
    assert main(["ask", "--fixtures", str(fixtures), "--seed", str(seed), "--jurisdiction", "XX-ZZ", "q"]) == 2
    assert "unknown jurisdiction: XX-ZZ" in capsys.readouterr().err


def test_postgres_adapter_needs_the_environment_variable(tmp_path, monkeypatch, capsys):
    _, seed = setup(tmp_path)
    monkeypatch.delenv("JRAG_DATABASE_URL", raising=False)
    code = main(["ask", "--adapter", "postgres", "--seed", str(seed), "--jurisdiction", "CA-ON", "overtime hours"])
    assert code == 2
    assert capsys.readouterr().err.strip() == "error: set JRAG_DATABASE_URL to use --adapter postgres"


def test_memory_adapter_needs_fixtures(tmp_path, capsys):
    _, seed = setup(tmp_path)
    code = main(["ask", "--seed", str(seed), "--jurisdiction", "CA-ON", "overtime hours"])
    assert code == 2
    assert capsys.readouterr().err.strip() == "error: --fixtures is required with --adapter memory"
