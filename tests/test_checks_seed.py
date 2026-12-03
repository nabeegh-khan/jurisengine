"""Reading seed CSV files into a check snapshot (seed format agreed with the seed-data track)."""
from datetime import date

import pytest

from jurisengine.checks.seed import SeedError, read_seed_dir


def write(tmp_path, name, text):
    (tmp_path / f"{name}.csv").write_text(text, encoding="utf-8")


def test_types_follow_the_column_names(tmp_path):
    write(tmp_path, "employment_event",
          "id,person_id,employer_id,location_id,kind,federal_work,hired_in,effective_from,effective_to\n"
          "e1,p1,m1,l1,hire,false,CA-ON,2020-01-01,\n")
    write(tmp_path, "question",
          "id,text,lang,tier,person_id,employer_id,jurisdiction,topic,expected,expected_reason,probe_pair\n"
          "q1,Q?,en,1,,,CA-ON,overtime,answer,,\n")
    snap = read_seed_dir(tmp_path)
    assert snap["employment_event"] == [{
        "id": "e1", "person_id": "p1", "employer_id": "m1", "location_id": "l1",
        "kind": "hire", "federal_work": False, "hired_in": "CA-ON",
        "effective_from": date(2020, 1, 1), "effective_to": None}]
    assert snap["question"][0]["tier"] == 1
    assert snap["question"][0]["person_id"] is None


def test_unknown_file_is_an_error(tmp_path):
    write(tmp_path, "employment_events", "id\ne1\n")
    with pytest.raises(SeedError, match="employment_events.csv"):
        read_seed_dir(tmp_path)


def test_reference_tables_are_not_seed_files(tmp_path):
    write(tmp_path, "jurisdiction", "code,name,level\nCA-ON,Ontario,provincial\n")
    with pytest.raises(SeedError, match="jurisdiction.csv"):
        read_seed_dir(tmp_path)


def test_bad_boolean_is_an_error(tmp_path):
    write(tmp_path, "location", "id,jurisdiction,exists_from,exists_to\nl1,CA-ON,2020-01-01,\n")
    write(tmp_path, "employment_event",
          "id,person_id,employer_id,location_id,kind,federal_work,hired_in,effective_from,effective_to\n"
          "e1,p1,m1,l1,hire,yes,CA-ON,2020-01-01,\n")
    with pytest.raises(SeedError, match=r"employment_event.csv line 2: federal_work"):
        read_seed_dir(tmp_path)


def test_bad_date_is_an_error(tmp_path):
    write(tmp_path, "location", "id,jurisdiction,exists_from,exists_to\nl1,CA-ON,2020-13-01,\n")
    with pytest.raises(SeedError, match=r"location.csv line 2: exists_from"):
        read_seed_dir(tmp_path)


def test_missing_files_mean_no_rows(tmp_path):
    assert read_seed_dir(tmp_path) == {}
