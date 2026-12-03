"""python -m jurisengine.checks: seed mode (fixtures + seed CSVs + locale files)."""
import json
from pathlib import Path

from jurisengine.checks.__main__ import main
from jurisengine.reference import CLARIFY_CODES, JURISDICTIONS, REASON_CODES, SCOPE_RULES

FIXTURE = Path(__file__).parent / "fixtures" / "sample_act.txt"


def make_dirs(tmp_path, locales):
    corpus, seed, loc = tmp_path / "corpus", tmp_path / "seed", tmp_path / "locales"
    for d in (corpus, seed, loc):
        d.mkdir()
    (corpus / "sample_act.txt").write_text(FIXTURE.read_text(encoding="utf-8"), encoding="utf-8")
    (seed / "topic_cell.csv").write_text(
        "topic,jurisdiction,status\novertime,CA-ON,confirmed\n", encoding="utf-8")
    (seed / "topic_cell_section.csv").write_text(
        "topic,jurisdiction,section_id\novertime,CA-ON,test-act:s2(1)\n", encoding="utf-8")
    for name, strings in locales.items():
        (loc / f"{name}.json").write_text(json.dumps(strings), encoding="utf-8")
    return ["--fixtures", str(corpus), "--seed", str(seed), "--locales", str(loc),
            "--as-of", "2026-11-12"]


def all_reasons():
    strings = {f"reason.{code}": code for code in REASON_CODES}
    return (strings | {f"clarify.{code}": code for code in CLARIFY_CODES}
            | {f"fact.{code}": code for code in CLARIFY_CODES}  # DESIGN 5.10: the page's statements
            | {"topic.overtime": "overtime"})  # DESIGN 5.16: a name for every topic with a cell


def test_clean_inputs_exit_zero(tmp_path, capsys):
    args = make_dirs(tmp_path, {"en": all_reasons()})
    assert main(args) == 0
    out = capsys.readouterr().out.splitlines()
    assert out == ["PASS check_cells", "PASS check_questions", "PASS check_events",
                   "PASS check_locales", "PASS check_licences"]


def test_a_failure_exits_non_zero(tmp_path, capsys):
    reasons = all_reasons()
    reasons.pop("reason.NOT_COVERED")
    args = make_dirs(tmp_path, {"en": reasons})
    assert main(args) == 1
    assert "  locale en: missing reason.NOT_COVERED" in capsys.readouterr().out


def test_reference_rows_cover_the_design():
    assert {j["code"] for j in JURISDICTIONS} == {"CA", "CA-NL", "CA-PE", "CA-NS", "CA-NB", "CA-QC", "CA-ON", "CA-MB", "CA-SK", "CA-AB", "CA-BC", "CA-YT", "CA-NT", "CA-NU"}  # all 14 (DESIGN 3.1)
    assert set(REASON_CODES) == {"NO_SUPPORT", "NOT_APPLICABLE", "NOT_IN_FORCE",
                                 "CITATION_INVALID", "JURISDICTION_UNRESOLVED", "NOT_COVERED",
                     "OUTSIDE_CONSOLIDATION"}
    assert set(SCOPE_RULES) == {"work_location", "federal_work", "qc_als_s2",
                                "sufficient_connection", "place_of_work_ab",
                                "place_of_work_nb"}  # AB, NB: DESIGN 3.1


def test_a_missing_fact_statement_fails(tmp_path, capsys):
    """DESIGN 5.10: the page shows fact.<code> for every clarifying fact; a missing key would be a 500."""
    reasons = all_reasons()
    reasons.pop("fact.work_location")
    args = make_dirs(tmp_path, {"en": reasons})
    assert main(args) == 1
    assert "  locale en: missing fact.work_location" in capsys.readouterr().out
