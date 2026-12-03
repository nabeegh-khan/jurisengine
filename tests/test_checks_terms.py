"""check_terms (DESIGN section 4, check 6; 5.13)."""
import csv
from datetime import date
from pathlib import Path

import pytest

from jurisengine.checks.__main__ import main
from jurisengine.checks.report import run_checks
from jurisengine.checks.terms import check_terms
from jurisengine.service.topics import load_topic_rules
from jurisengine.snapshot import build_snapshot

ROOT = Path(__file__).resolve().parents[1]
TERMS = ROOT / "data" / "terms" / "term_pair.csv"
AS_OF = date(2026, 11, 12)


@pytest.fixture(scope="module")
def snapshot():
    return build_snapshot(ROOT / "data" / "corpus", ROOT / "data" / "seed")


@pytest.fixture(scope="module")
def rules():
    return load_topic_rules("en")


def shipped() -> list[dict]:
    with TERMS.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def with_change(index: int, **changes) -> list[dict]:
    rows = shipped()
    rows[index] = {**rows[index], **changes}
    return rows


def test_the_shipped_file_passes(snapshot, rules):
    assert check_terms(snapshot, shipped(), rules) == []


def test_an_unknown_topic_fails_naming_the_row(snapshot, rules):
    problems = check_terms(snapshot, with_change(0, topic="overtime_monthly"), rules)
    assert problems == ["term pair ca-overtime: topic overtime_monthly has no confirmed cell in CA"]


def test_a_topic_with_no_confirmed_cell_in_the_pairs_jurisdiction_fails(snapshot, rules):
    rows = with_change(0, jurisdiction="CA-QC")
    problems = check_terms(snapshot, rows, rules)
    assert "term pair ca-overtime: topic overtime_weekly has no confirmed cell in CA-QC" in problems


def test_an_instrument_that_is_not_ingested_fails_naming_the_row(snapshot, rules):
    problems = check_terms(snapshot, with_change(1, instrument_id="qc-als"), rules)
    assert "term pair ca-general-holiday: instrument qc-als is not ingested" in problems


def test_an_instrument_of_another_jurisdiction_fails(snapshot, rules):
    problems = check_terms(snapshot, with_change(1, instrument_id="on-esa-2000"), rules)
    assert "term pair ca-general-holiday: instrument on-esa-2000 belongs to CA-ON, not CA" in problems


def test_a_source_section_outside_the_instrument_fails(snapshot, rules):
    problems = check_terms(snapshot, with_change(2, source_section="on-esa-2000:s1(1)"), rules)
    assert "term pair ca-vacation-pay: section on-esa-2000:s1(1) is not a section of ca-clc-1985" in problems


def test_an_english_term_that_is_not_in_the_source_text_fails(snapshot, rules):
    problems = check_terms(snapshot, with_change(2, term_en="annual vacation pay"), rules)
    assert problems == ['term pair ca-vacation-pay: section ca-clc-1985:s183 text has no "annual vacation pay"']


def test_a_french_term_that_is_not_in_the_source_text_in_parentheses_fails(snapshot, rules):
    problems = check_terms(snapshot, with_change(0, term="temps supplémentaire"), rules)
    assert problems == ['term pair ca-overtime: section ca-clc-1985:s166 text has no "(temps supplémentaire)"']


def test_a_duplicate_id_fails(snapshot, rules):
    problems = check_terms(snapshot, with_change(1, id="ca-overtime"), rules)
    assert "term pair ca-overtime: duplicate id" in problems


@pytest.mark.parametrize("field", ["source_url", "read_date", "term_en", "term", "source_citation"])
def test_an_empty_field_fails_naming_the_row(snapshot, rules, field):
    problems = check_terms(snapshot, with_change(0, **{field: " "}), rules)
    assert f"term pair ca-overtime: missing {field}" in problems


def test_a_french_term_the_english_rules_match_fails(snapshot, rules):
    rows = with_change(0, term="overtime")  # an English word given as the French term
    assert "term pair ca-overtime: the English topic rules match \"overtime\"" in check_terms(snapshot, rows, rules)


def test_the_report_runs_check_terms_only_when_pairs_are_given(snapshot):
    without, _ = run_checks(snapshot, {"en": {}}, AS_OF)
    assert not any("check_terms" in line for line in without)
    lines, _ = run_checks(snapshot, {"en": {}}, AS_OF, term_pairs=shipped())
    assert lines[-1] == "PASS check_terms"


def test_the_command_line_runs_check_terms_on_the_shipped_files(capsys):
    code = main(["--fixtures", str(ROOT / "data" / "corpus"), "--seed", str(ROOT / "data" / "seed"),
                 "--locales", str(ROOT / "locales"), "--terms", str(TERMS), "--as-of", "2026-11-12"])
    out = capsys.readouterr().out.splitlines()
    assert code == 0, out
    assert out[-2:] == ["PASS check_terms", "PASS check_corpus"]  # DESIGN 4: check 7 runs after 6


def test_terms_with_database_mode_is_a_usage_error(monkeypatch):
    monkeypatch.setenv("JRAG_DATABASE_URL", "postgresql://localhost/none")
    with pytest.raises(SystemExit) as raised:
        main(["--database", "--locales", str(ROOT / "locales"), "--terms", str(TERMS)])
    assert raised.value.code == 2


def test_a_source_citation_that_is_not_the_sections_citation_fails(snapshot, rules):
    problems = check_terms(snapshot, with_change(0, source_citation="CLC, s. 167"), rules)
    assert problems == ['term pair ca-overtime: source_citation "CLC, s. 167" is not the citation of '
                        'ca-clc-1985:s166 ("CLC, s. 166")']


def test_an_english_term_found_only_inside_a_longer_word_fails(snapshot, rules):
    problems = check_terms(snapshot, with_change(0, term_en="time"), rules)  # inside "overtime"
    assert problems == ['term pair ca-overtime: section ca-clc-1985:s166 text has no "time"']


def test_an_english_term_in_another_case_or_plural_is_found_as_the_matcher_finds_it(snapshot, rules):
    assert check_terms(snapshot, with_change(0, term_en="Overtimes"), rules) == []


def test_the_command_line_reads_the_file_with_the_adapters_loader(tmp_path, capsys):
    """A file the adapters would refuse (an extra column) is an input error, not a pass."""
    lines = TERMS.read_text(encoding="utf-8").splitlines()
    path = tmp_path / "term_pair.csv"
    path.write_text("\n".join([lines[0] + ",note"] + [row + ",x" for row in lines[1:]]) + "\n", encoding="utf-8")
    code = main(["--fixtures", str(ROOT / "data" / "corpus"), "--seed", str(ROOT / "data" / "seed"),
                 "--locales", str(ROOT / "locales"), "--terms", str(path), "--as-of", "2026-11-12"])
    assert code == 2
    assert "header must be" in capsys.readouterr().err


def test_a_cell_for_the_pairs_topic_that_is_not_confirmed_fails(snapshot, rules):
    cells = [dict(c, status="needs_read") if (c["topic"], c["jurisdiction"]) == ("overtime_weekly", "CA") else c
             for c in snapshot["topic_cell"]]
    problems = check_terms({**snapshot, "topic_cell": cells}, shipped(), rules)
    assert problems == ["term pair ca-overtime: topic overtime_weekly has no confirmed cell in CA"]


def test_an_english_term_with_no_content_words_fails(snapshot, rules):
    problems = check_terms(snapshot, with_change(0, term_en="of the"), rules)  # both are stopwords
    assert problems == ['term pair ca-overtime: term_en "of the" has no content words']


def test_a_french_word_in_the_text_but_not_alone_in_parentheses_fails(snapshot, rules):
    problems = check_terms(snapshot, with_change(0, term="supplémentaires"), rules)
    assert 'term pair ca-overtime: section ca-clc-1985:s166 text has no "(supplémentaires)"' in problems


def test_a_language_other_than_en_or_fr_fails(snapshot, rules):  # DESIGN 5.18
    assert "term pair ca-overtime: lang de is not en or fr" in check_terms(snapshot, with_change(0, lang="de"), rules)


def test_an_english_row_needs_its_term_as_whole_words_not_in_parentheses(snapshot, rules):  # DESIGN 5.18
    present = check_terms(snapshot, with_change(2, term="year of employment", lang="en"), rules)
    assert not any("text has no" in p for p in present)
    absent = check_terms(snapshot, with_change(2, term="holiday leave", lang="en"), rules)
    assert 'term pair ca-vacation-pay: section ca-clc-1985:s183 text has no "holiday leave"' in absent
