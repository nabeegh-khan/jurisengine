"""DESIGN 6.5: the error log of real mistakes. Detection: every row's logged wrong response
scores wrong. Non-recurrence: the row's request, run through today's pipeline (memory adapter,
extractive generator), scores right; open rows (fix_commit null) are strict xfail."""
import json
from pathlib import Path

import pytest

from jurisengine.harness.error_log import InputError, is_right, load_rows, replay

ROOT = Path(__file__).resolve().parents[1]
LOG = ROOT / "data" / "errors" / "error_log.jsonl"
ROWS = load_rows(LOG) if LOG.exists() else []


def _case(row):
    marks = [] if row["fix_commit"] else [pytest.mark.xfail(strict=True, raises=AssertionError)]
    return pytest.param(row, id=row["id"], marks=marks)


def test_the_log_exists_and_has_rows():
    assert ROWS, "data/errors/error_log.jsonl has no rows"


@pytest.mark.parametrize("row", [pytest.param(r, id=r["id"]) for r in ROWS])
def test_detection_the_logged_wrong_response_scores_wrong(row):
    assert not is_right(row, row["wrong"])


@pytest.mark.parametrize("row", [_case(r) for r in ROWS])
def test_nonrecurrence_today_the_request_scores_right(row):
    assert is_right(row, replay(row))


def _write(tmp_path, rows):
    path = tmp_path / "log.jsonl"
    path.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
    return path


def test_a_duplicate_id_is_an_input_error(tmp_path):
    with pytest.raises(InputError, match="duplicate"):
        load_rows(_write(tmp_path, [ROWS[0], ROWS[0]]))


def test_an_outcome_the_data_do_not_bear_out_is_an_input_error(tmp_path):
    row = dict(ROWS[0], outcome="wrong_section")  # e001 is answered_should_refuse
    with pytest.raises(InputError, match="outcome"):
        load_rows(_write(tmp_path, [row]))


def test_a_missing_key_is_an_input_error(tmp_path):
    row = {k: v for k, v in ROWS[0].items() if k != "cause"}
    with pytest.raises(InputError, match="cause"):
        load_rows(_write(tmp_path, [row]))


def test_an_unknown_cause_is_an_input_error(tmp_path):
    with pytest.raises(InputError, match="cause"):
        load_rows(_write(tmp_path, [dict(ROWS[0], cause="bad_luck")]))


def test_a_refusal_without_a_reason_code_is_an_input_error(tmp_path):
    row = json.loads(json.dumps(ROWS[0]))
    row["expected"]["reason_code"] = None
    with pytest.raises(InputError, match="reason_code"):
        load_rows(_write(tmp_path, [row]))


def test_an_expected_answer_with_no_sections_is_an_input_error(tmp_path):
    row = json.loads(json.dumps(ROWS[1]))
    row["expected"]["sections"] = []
    with pytest.raises(InputError, match="sections"):
        load_rows(_write(tmp_path, [row]))


def test_a_right_jurisdiction_is_required_when_given():
    row = ROWS[1]
    response = dict(row["wrong"], citations=[{"section_id": "bc-esa-1996:s37(1)"}], jurisdiction="CA-ON")
    assert not is_right(row, response)
    assert is_right(row, dict(response, jurisdiction="CA-BC"))


# Verifier pass 1 on #140: outcome order, a row where no outcome holds, nested keys, the
# untested checks, notices and the strict xfail.

def _refusal_row(**expected):
    row = json.loads(json.dumps(ROWS[0]))
    row["wrong"] = {"status": "refusal", "jurisdiction": "CA-BC", "reason_code": "NO_SUPPORT",
                    "citations": [], "caveats": []}
    row["expected"].update(expected)
    return row


def test_two_refusals_with_the_same_code_in_different_jurisdictions_are_wrong_jurisdiction(tmp_path):
    row = dict(_refusal_row(jurisdiction="CA-ON"), outcome="wrong_jurisdiction")
    assert load_rows(_write(tmp_path, [row]))[0]["outcome"] == "wrong_jurisdiction"


@pytest.mark.parametrize("outcome", [None, "not_an_outcome"])
def test_an_outcome_outside_the_list_is_an_input_error(tmp_path, outcome):
    row = dict(_refusal_row(jurisdiction="CA-BC"), outcome=outcome)
    with pytest.raises(InputError, match="outcome"):
        load_rows(_write(tmp_path, [row]))


@pytest.mark.parametrize("outcome", ["wrong_section", "wrong_reason", "wrong_jurisdiction"])
def test_a_row_where_no_outcome_holds_is_an_input_error(tmp_path, outcome):
    # same status, code and jurisdiction as expected: the wrong response scores right
    row = dict(_refusal_row(jurisdiction="CA-BC"), outcome=outcome)
    with pytest.raises(InputError, match="no outcome holds"):
        load_rows(_write(tmp_path, [row]))


def test_two_refusals_with_different_codes_are_wrong_reason(tmp_path):
    row = dict(_refusal_row(jurisdiction="CA-BC", reason_code="NOT_COVERED"), outcome="wrong_reason")
    assert load_rows(_write(tmp_path, [row]))[0]["outcome"] == "wrong_reason"


def test_a_refusal_where_an_answer_was_expected_is_refused_should_answer(tmp_path):
    row = json.loads(json.dumps(ROWS[1]))
    row["wrong"] = {"status": "refusal", "jurisdiction": "CA-BC", "reason_code": "NO_SUPPORT",
                    "citations": [], "caveats": []}
    row["outcome"] = "refused_should_answer"
    assert load_rows(_write(tmp_path, [row]))[0]["outcome"] == "refused_should_answer"


@pytest.mark.parametrize("line", ["{not json", "[1, 2]", "\"e001\""])
def test_a_malformed_line_is_an_input_error(tmp_path, line):
    path = tmp_path / "log.jsonl"
    path.write_text(line + "\n", encoding="utf-8")
    with pytest.raises(InputError, match="line 1"):
        load_rows(path)


@pytest.mark.parametrize("part,key", [("request", "role"), ("request", "as_of"),
                                      ("wrong", "caveats"), ("expected", "notices")])
def test_a_missing_nested_key_is_an_input_error(tmp_path, part, key):
    row = json.loads(json.dumps(ROWS[0]))
    del row[part][key]
    with pytest.raises(InputError, match=key):
        load_rows(_write(tmp_path, [row]))


def _broken(path, value):
    row = json.loads(json.dumps(ROWS[1]))
    target = row
    for key in path[:-1]:
        target = target[key]
    target[path[-1]] = value
    return row


@pytest.mark.parametrize("path,value,match", [
    (("expected", "reason_code"), "NO_SUPPORT", "reason_code"),
    (("request", "period_from"), "12/11/2026", "period_from"),
    (("request", "as_of"), "20261112", "as_of"),
    (("extra",), 1, "unknown"),
    (("wrong", "citations"), "s37", "citations"),
    (("wrong", "caveats"), None, "caveats"),
    (("wrong", "citations"), [{"id": "bc-esa-1996:s37(1)"}], "section_id"),
    (("wrong", "status"), "maybe", "status"),
    (("expected", "notices"), "notice.foreign_law", "list of locale keys"),
    (("expected", "sections"), [37], "sections"),
    (("id",), "row-2", "id"),
])
def test_each_input_check_rejects_its_case(tmp_path, path, value, match):
    with pytest.raises(InputError, match=match):
        load_rows(_write(tmp_path, [_broken(path, value)]))


def test_notices_on_an_expected_refusal_are_an_input_error(tmp_path):
    row = json.loads(json.dumps(ROWS[0]))
    row["expected"]["notices"] = ["notice.foreign_law"]
    with pytest.raises(InputError, match="notices"):
        load_rows(_write(tmp_path, [row]))


def _notice_row(caveats):
    row = json.loads(json.dumps(ROWS[1]))
    row["wrong"]["citations"] = [{"section_id": "bc-esa-1996:s37(1)"}]
    row["wrong"]["caveats"] = caveats
    row["expected"]["notices"] = ["notice.foreign_law"]
    row["outcome"] = "missing_notice"
    return row


def test_a_missing_notice_is_scored_wrong_and_the_rendered_notice_right(tmp_path):
    from jurisengine.service.locale import load_locale
    notice = load_locale("en")["notice.foreign_law"].format(jurisdiction_name="British Columbia")  # DESIGN 5.34
    row = load_rows(_write(tmp_path, [_notice_row([])]))[0]
    assert not is_right(row, row["wrong"])
    assert is_right(row, dict(row["wrong"], caveats=[notice]))


def test_a_notice_row_whose_wrong_response_carries_the_notice_is_an_input_error(tmp_path):
    from jurisengine.service.locale import load_locale
    notice = load_locale("en")["notice.foreign_law"].format(jurisdiction_name="British Columbia")  # DESIGN 5.34
    with pytest.raises(InputError, match="outcome"):
        load_rows(_write(tmp_path, [_notice_row([notice])]))


def test_an_open_row_is_strict_xfail_on_assertion_only():
    mark = _case(dict(ROWS[0], fix_commit=None)).marks[0]
    assert mark.name == "xfail"
    assert mark.kwargs == {"strict": True, "raises": AssertionError}
    assert not _case(ROWS[0]).marks


# Verifier pass 3 on #140: "the first outcome that holds" when two hold at once; the remaining
# built checks.

def test_a_different_code_in_a_different_jurisdiction_is_wrong_reason_first(tmp_path):
    row = dict(_refusal_row(jurisdiction="CA-ON", reason_code="NOT_COVERED"),
               outcome="wrong_reason")
    assert load_rows(_write(tmp_path, [row]))[0]["outcome"] == "wrong_reason"


def test_a_wrong_section_in_a_different_jurisdiction_is_wrong_jurisdiction_first(tmp_path):
    row = dict(json.loads(json.dumps(ROWS[1])), outcome="wrong_jurisdiction")
    row["wrong"]["jurisdiction"] = "CA-ON"  # and its citations (s. 40) are wrong too
    assert load_rows(_write(tmp_path, [row]))[0]["outcome"] == "wrong_jurisdiction"


def test_a_wrong_section_without_the_notice_is_wrong_section_first(tmp_path):
    row = json.loads(json.dumps(ROWS[1]))  # wrong cites s. 40 and carries no notice
    row["expected"]["notices"] = ["notice.foreign_law"]
    assert load_rows(_write(tmp_path, [row]))[0]["outcome"] == "wrong_section"


@pytest.mark.parametrize("path,value,match", [
    (("expected", "notices"), ["notice.foreign_law", 3], "list of locale keys"),
    (("wrong", "caveats"), ["text", 3], "caveats"),
    (("request", "as_of"), "2026-02-30", "valid date"),
    (("id",), "e٠٠١", "look like e001"),
    (("expected", "notices"), ["notice.nope"], "notice"),
])
def test_more_input_checks_reject_their_case(tmp_path, path, value, match):
    with pytest.raises(InputError, match=match):
        load_rows(_write(tmp_path, [_broken(path, value)]))


def test_sections_on_an_expected_refusal_are_an_input_error(tmp_path):
    row = json.loads(json.dumps(ROWS[0]))
    row["expected"]["sections"] = ["on-esa-2000:s22(1)"]
    with pytest.raises(InputError, match="sections"):
        load_rows(_write(tmp_path, [row]))
