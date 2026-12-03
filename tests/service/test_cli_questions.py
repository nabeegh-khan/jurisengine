"""cli run --questions DIR runs a question set apart from the seed's (DESIGN 5.3 rule 5)."""
import json

from jurisengine.service.cli import main
from test_cli import setup


def test_run_reads_questions_from_the_questions_dir(tmp_path):
    fixtures, seed = setup(tmp_path)
    probes = tmp_path / "probes"
    probes.mkdir()
    (probes / "question.csv").write_text(
        "id,text,lang,tier,person_id,employer_id,jurisdiction,topic,expected,expected_reason,probe_pair\n"
        "pr1,How many hours of overtime pay am I owed?,en,1,p1,e1,CA-ON,overtime_weekly,answer,,\n",
        encoding="utf-8")
    out = tmp_path / "run.jsonl"
    code = main(["run", "--fixtures", str(fixtures), "--seed", str(seed), "--questions", str(probes),
                 "--as-of", "2026-11-12", "--out", str(out)])
    assert code == 0
    lines = [json.loads(l) for l in out.read_text(encoding="utf-8").splitlines()]
    assert [l["question_id"] for l in lines] == ["pr1"]
    assert lines[0]["response"]["jurisdiction"] == "CA-ON"


def test_ask_takes_a_period(tmp_path, capsys):
    fixtures, seed = setup(tmp_path)
    code = main(["ask", "--fixtures", str(fixtures), "--seed", str(seed), "--person", "p1",
                 "--employer", "e1", "--as-of", "2026-11-12", "--period-from", "2026-11-09",
                 "How many hours of overtime pay am I owed?"])
    assert code == 0
    assert "status:" in capsys.readouterr().out


def test_period_starting_after_as_of_is_an_input_error_even_with_an_override(tmp_path, capsys):
    fixtures, seed = setup(tmp_path)
    code = main(["ask", "--fixtures", str(fixtures), "--seed", str(seed), "--jurisdiction", "CA-ON",
                 "--as-of", "2026-11-12", "--period-from", "2026-11-13", "Overtime?"])
    assert code == 2
    assert "period_from" in capsys.readouterr().err
