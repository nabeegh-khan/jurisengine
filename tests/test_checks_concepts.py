"""check_terms extended to the concept_scope rows (DESIGN 5.18, test 6; section 4, check 6)."""
import csv
from datetime import date
from pathlib import Path

import pytest

from jurisengine.checks.__main__ import main
from jurisengine.checks.terms import check_concept_scope
from jurisengine.service.locale import load_locale
from jurisengine.service.topics import load_topic_rules
from jurisengine.snapshot import build_snapshot

ROOT = Path(__file__).resolve().parents[1]
CONCEPTS = ROOT / "data" / "terms" / "concept_scope.csv"


@pytest.fixture(scope="module")
def snapshot():
    return build_snapshot(ROOT / "data" / "corpus", ROOT / "data" / "seed")


def shipped() -> list[dict]:
    with CONCEPTS.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def check(snapshot, rows, locale=None):
    return check_concept_scope(snapshot, rows, locale or load_locale("en"), load_topic_rules("en"))


def first(**changes) -> list[dict]:
    rows = shipped()
    rows[0] = {**rows[0], **changes}
    return rows


def name(row) -> str:
    return f"concept row {row['topic']}/{row['jurisdiction']}"


def test_the_shipped_file_passes(snapshot):
    assert shipped() and check(snapshot, shipped()) == []


@pytest.mark.parametrize("column", ["url", "read_date", "citation", "term", "lang"])
def test_a_blank_column_fails(snapshot, column):
    rows = first(**{column: ""})
    assert f"{name(rows[0])}: missing {column}" in check(snapshot, rows)


def test_a_read_date_that_is_not_a_date_fails(snapshot):
    rows = first(read_date="13 Nov 2026")
    assert f"{name(rows[0])}: read_date 13 Nov 2026 is not an ISO date" in check(snapshot, rows)


def test_a_topic_without_a_locale_name_fails(snapshot):
    locale = {k: v for k, v in load_locale("en").items() if k != f"topic.{shipped()[0]['topic']}"}
    rows = shipped()
    assert f"{name(rows[0])}: locale has no topic.{rows[0]['topic']}" in check(snapshot, rows, locale)


def test_a_missing_not_covered_text_fails(snapshot):
    locale = {k: v for k, v in load_locale("en").items() if k != "not_covered.concept"}
    assert f"{name(shipped()[0])}: locale has no not_covered.concept" in check(snapshot, shipped(), locale)


def test_a_topic_the_rules_do_not_know_fails(snapshot):
    rows = first(topic="overtime_monthly")
    assert f"{name(rows[0])}: topic overtime_monthly has no English topic rule" in check(snapshot, rows)


def test_a_row_where_the_topic_has_a_cell_fails(snapshot):
    rows = first(topic="vacation", jurisdiction="CA-ON")
    assert f"{name(rows[0])}: topic vacation has a cell in CA-ON" in check(snapshot, rows)


def test_a_row_naming_an_ingested_instruments_provision_by_url_fails(snapshot):
    rows = first(url="https://laws-lois.justice.gc.ca/eng/acts/L-2/section-125.html")
    assert f"{name(rows[0])}: names ingested instrument ca-clc-1985" in check(snapshot, rows)


def test_a_row_naming_an_ingested_instruments_provision_by_citation_fails(snapshot):
    rows = first(citation="Canada Labour Code, R.S.C. 1985, c. L-2, s. 125(1)(z.16)")
    assert f"{name(rows[0])}: names ingested instrument ca-clc-1985" in check(snapshot, rows)


def test_a_bad_language_fails(snapshot):
    rows = first(lang="de")
    assert f"{name(rows[0])}: lang de is not en or fr" in check(snapshot, rows)


def test_the_cli_runs_the_concept_check_beside_the_term_file(capsys):
    code = main(["--fixtures", str(ROOT / "data" / "corpus"), "--seed", str(ROOT / "data" / "seed"),
                 "--locales", str(ROOT / "locales"), "--terms", str(ROOT / "data" / "terms" / "term_pair.csv"),
                 "--as-of", date(2026, 11, 12).isoformat()])
    out = capsys.readouterr().out
    assert "PASS check_terms" in out and code == 0


def test_the_cli_fails_check_terms_on_a_broken_concept_file_beside_the_term_file(tmp_path, capsys):
    terms = tmp_path / "term_pair.csv"
    terms.write_bytes((ROOT / "data" / "terms" / "term_pair.csv").read_bytes())
    text = CONCEPTS.read_text(encoding="utf-8").splitlines()
    header, row = text[0], next(csv.DictReader(text))
    row["url"] = ""
    with (tmp_path / "concept_scope.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, header.split(","))
        writer.writeheader()
        writer.writerow(row)
    code = main(["--fixtures", str(ROOT / "data" / "corpus"), "--seed", str(ROOT / "data" / "seed"),
                 "--locales", str(ROOT / "locales"), "--terms", str(terms), "--as-of", "2026-11-12"])
    out = capsys.readouterr().out
    assert code == 1 and f"{name(row)}: missing url" in out
