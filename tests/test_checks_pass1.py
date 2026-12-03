"""Step 3 verifier pass 1 findings (E1, E2, S1-S4, N4)."""
from datetime import date

import pytest

from jurisengine.checks import check_events, check_locales, check_questions
from jurisengine.checks.seed import SeedError, read_seed_dir

JUR = [{"code": c} for c in ("CA", "CA-ON", "CA-QC", "CA-BC")]
CODES = [{"code": c} for c in ("NO_SUPPORT", "JURISDICTION_UNRESOLVED")]


def test_missing_english_locale_is_a_problem():
    assert check_locales({"reason_code": CODES[:1]}, {}) == ["locale en: missing"]


def loc(lid, jur):
    return {"id": lid, "jurisdiction": jur, "exists_from": date(2019, 1, 1), "exists_to": None}


@pytest.mark.parametrize("locations,problem", [
    ([loc("l1", None)], "location l1: no jurisdiction"),
    ([loc("l1", "CA-XX")], "location l1: unknown jurisdiction CA-XX"),
    ([loc("l1", None), loc("l1", "CA-ON")], "location l1: no jurisdiction"),
])
def test_location_must_map_to_one_known_jurisdiction(locations, problem):
    snap = {"jurisdiction": JUR, "location": locations, "employment_event": [],
            "person_residence": []}
    assert problem in check_events(snap)


def test_event_at_an_unknown_location_is_a_problem():
    event = {"id": "e1", "person_id": "p1", "employer_id": "m1", "location_id": "zz",
             "kind": "hire", "effective_from": date(2020, 1, 1), "effective_to": None}
    res = [{"person_id": "p1", "jurisdiction": "CA-ON", "kind": k,
            "effective_from": date(2019, 1, 1), "effective_to": None}
           for k in ("residence", "domicile")]
    snap = {"location": [], "employment_event": [event], "person_residence": res}
    assert check_events(snap) == ["event e1: location zz does not exist"]


def q(qid, jur="CA-ON", expected="answer", reason=None, person=None, employer=None):
    return {"id": qid, "jurisdiction": jur, "expected": expected, "expected_reason": reason,
            "person_id": person, "employer_id": employer}


def test_unknown_reason_code_is_a_problem():
    snap = {"jurisdiction": JUR, "reason_code": CODES, "section": [],
            "question": [q("q1", expected="refusal", reason="NO_SUPORT")]}
    assert check_questions(snap) == ["question q1: unknown reason code NO_SUPORT"]


def test_expected_section_must_share_the_questions_jurisdiction():
    snap = {"jurisdiction": JUR, "reason_code": CODES,
            "section": [{"id": "bc:s1", "jurisdiction": "CA-BC"}],
            "question": [q("q1")],
            "question_section": [{"question_id": "q1", "jurisdiction": "CA-ON",
                                  "section_id": "bc:s1"}]}
    assert check_questions(snap) == [
        "question q1: expected section bc:s1 belongs to CA-BC, not CA-ON"]


def test_unresolved_reason_with_a_jurisdiction_is_a_problem():
    snap = {"jurisdiction": JUR, "reason_code": CODES, "section": [],
            "question": [q("q1", expected="refusal", reason="JURISDICTION_UNRESOLVED",
                           person="p1", employer="m1")]}
    assert check_questions(snap) == [
        "question q1: JURISDICTION_UNRESOLVED but has jurisdiction CA-ON"]


def write(tmp_path, name, text):
    (tmp_path / f"{name}.csv").write_text(text, encoding="utf-8")


def test_seed_header_must_match_the_table(tmp_path):
    write(tmp_path, "topic_cell", "topic,jurisdiction\novertime,CA-ON\n")
    with pytest.raises(SeedError, match="topic_cell.csv: header missing status"):
        read_seed_dir(tmp_path)


def test_seed_misspelled_column_is_rejected(tmp_path):
    write(tmp_path, "location", "id,jurisdiction,exists_from,exists_too\nl1,CA-ON,2019-01-01,\n")
    with pytest.raises(SeedError, match="location.csv: header missing exists_to; unknown exists_too"):
        read_seed_dir(tmp_path)


def test_seed_short_row_is_rejected(tmp_path):
    write(tmp_path, "location", "id,jurisdiction,exists_from,exists_to\nl1,CA-ON\n")
    with pytest.raises(SeedError, match="location.csv line 2: 2 fields, expected 4"):
        read_seed_dir(tmp_path)


FIXTURE_DIR = __import__("pathlib").Path(__file__).parent / "fixtures"


def _inst_csv(status, iid="other-act"):
    return ("id,jurisdiction,title,short_cite,kind,consolidation_date,source_url,licence,"
            "ingest_status,read_date,read_method,scope_rule,scope_citation,scope_url\n"
            f"{iid},CA-BC,T,T,statute,2026-01-01,https://x,none,{status},2026-11-12,x,"
            "sufficient_connection,T s. 1,https://x\n")


def test_seed_instrument_must_be_not_licensed(tmp_path):
    from jurisengine.checks.__main__ import build_snapshot
    write(tmp_path, "instrument", _inst_csv("ingested"))
    with pytest.raises(SeedError, match="instrument.csv: other-act is ingested"):
        build_snapshot(FIXTURE_DIR, tmp_path)


def test_seed_instrument_cannot_repeat_a_fixture(tmp_path):
    from jurisengine.checks.__main__ import build_snapshot
    write(tmp_path, "instrument", _inst_csv("not_licensed", iid="test-act"))
    with pytest.raises(SeedError, match="instrument.csv: test-act is also a statute fixture"):
        build_snapshot(FIXTURE_DIR, tmp_path)


def test_duplicated_header_column_is_rejected(tmp_path):
    write(tmp_path, "person", "id,id\np1,p1\n")
    with pytest.raises(SeedError, match="person.csv: header repeats id"):
        read_seed_dir(tmp_path)


def test_questions_without_a_jurisdiction_table_skip_the_code_test():
    snap = {"question": [q("q1")], "section": []}
    assert check_questions(snap) == []
