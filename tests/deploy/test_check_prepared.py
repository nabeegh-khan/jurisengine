"""DESIGN 5.12 "Hosted reload" (#177): after a reload, every prepared entry is asked on the public page
as the page asks it, and passes only when status, jurisdiction and refusal code equal its `expect`."""
import json
import subprocess
import sys

import pytest
from check_prepared import main, run
from shipped import ROOT

URL = "https://demo.example.invalid"
ON = {"id": "overtime-46h-on", "label": "Ontario", "question": "How much overtime?", "record_id": "on-worker",
      "expect": {"status": "answer", "jurisdiction": "CA-ON", "reason_code": None}}
QC = {"id": "remote-qc", "label": "Quebec", "question": "How much overtime?", "record_id": "remote-qc",
      "expect": {"status": "refusal", "jurisdiction": None, "reason_code": "JURISDICTION_UNRESOLVED"}}
CHECK = {"id": "validator-check", "label": "Validator", "question": "How much overtime?", "record_id": "on-worker",
         "check": "validator", "expect": {"status": "answer", "jurisdiction": "CA-ON", "reason_code": None}}


def _json(status, value):
    return status, json.dumps(value).encode("utf-8")


def _page(prepared, answers, version=(200, b'{"commit": "abc1234", "region": "yul1"}')):
    """A fake page: GET /api/prepared, GET /api/version, POST answers looked up by (path, body)."""
    calls = []

    def fetch(method, url, body, timeout):
        calls.append((method, url, body))
        path = url[len(URL):]
        if (method, path) == ("GET", "/api/prepared"):
            return prepared
        if (method, path) == ("GET", "/api/version"):
            return version
        key = (path, None if body is None else json.loads(body))
        answer = answers[json.dumps(key, sort_keys=True)]
        if isinstance(answer, Exception):
            raise answer
        return answer
    return fetch, calls


def _key(path, body):
    return json.dumps((path, body), sort_keys=True)


def _ask(entry):
    return _key("/api/answer", {"question": entry["question"], "record_id": entry["record_id"]})


def _outcome(entry, **change):
    out = {"status": entry["expect"]["status"], "jurisdiction": entry["expect"]["jurisdiction"],
           "reason_code": entry["expect"]["reason_code"]}
    out.update(change)
    return _json(200, out)


def test_every_entry_matching_passes_and_each_is_named():
    fetch, calls = _page(_json(200, [ON, QC, CHECK]), {
        _ask(ON): _outcome(ON), _ask(QC): _outcome(QC), _key("/api/validator-check", None): _outcome(CHECK)})
    ok, lines = run(URL, fetch)
    assert ok
    text = "\n".join(lines)
    assert all(e["id"] in text for e in (ON, QC, CHECK))
    assert "abc1234" in text


def test_the_validator_entry_goes_to_its_endpoint_with_no_body():
    fetch, calls = _page(_json(200, [CHECK]), {_key("/api/validator-check", None): _outcome(CHECK)})
    assert run(URL, fetch)[0]
    assert ("POST", URL + "/api/validator-check", None) in calls
    assert not any(url.endswith("/api/answer") for _, url, _ in calls)


def test_an_answer_entry_sends_exactly_question_and_record():
    fetch, calls = _page(_json(200, [ON]), {_ask(ON): _outcome(ON)})
    run(URL, fetch)
    sent = [json.loads(body) for method, url, body in calls if url.endswith("/api/answer")]
    assert sent == [{"question": ON["question"], "record_id": ON["record_id"]}]


@pytest.mark.parametrize("change", [{"status": "refusal"}, {"jurisdiction": "CA-QC"},
                                    {"reason_code": "NO_SUPPORT"}])
def test_a_mismatch_fails_naming_the_entry_and_the_field(change):
    fetch, _ = _page(_json(200, [ON, QC]), {_ask(ON): _outcome(ON, **change), _ask(QC): _outcome(QC)})
    ok, lines = run(URL, fetch)
    assert not ok
    bad = [line for line in lines if ON["id"] in line]
    assert bad and any(next(iter(change)) in line for line in bad)


def test_a_server_error_fails_and_the_other_entries_are_still_asked():
    fetch, calls = _page(_json(200, [QC, ON]), {
        _ask(QC): (500, b'{"detail":"the record\'s shifts disagree with its employment record"}'),
        _ask(ON): _outcome(ON)})
    ok, lines = run(URL, fetch)
    assert not ok
    assert any(QC["id"] in line and "500" in line for line in lines)
    assert any(url.endswith("/api/answer") and json.loads(body)["record_id"] == "on-worker"
               for _, url, body in calls if body)


def test_no_answer_fails_without_a_traceback():
    fetch, _ = _page(_json(200, [ON]), {_ask(ON): OSError("connection reset")})
    ok, lines = run(URL, fetch)
    assert not ok and any(ON["id"] in line and "OSError" in line for line in lines)


@pytest.mark.parametrize("prepared", [_json(200, []), _json(200, {"not": "a list"}), (200, b"<html>"),
                                      (503, b'{"detail":"service unavailable"}')])
def test_no_usable_prepared_list_fails(prepared):
    fetch, _ = _page(prepared, {})
    ok, lines = run(URL, fetch)
    assert not ok and any("prepared" in line for line in lines)


def test_a_version_that_cannot_be_read_is_reported_not_fatal():
    fetch, _ = _page(_json(200, [ON]), {_ask(ON): _outcome(ON)}, version=(404, b"{}"))
    ok, lines = run(URL, fetch)
    assert ok and any("version" in line for line in lines)


def test_an_entry_whose_expect_lacks_a_field_makes_the_list_malformed():
    partial = {**ON, "expect": {"status": "answer", "jurisdiction": "CA-ON"}}
    fetch, _ = _page(_json(200, [partial]), {_ask(ON): _outcome(ON)})
    ok, lines = run(URL, fetch)
    assert not ok and any("prepared" in line for line in lines)


# verifier pass 1 on #193, S3: a stale or wrong deployment's list must not pass "N of N"
def test_a_page_list_missing_an_entry_of_the_repo_file_fails_naming_it():
    fetch, _ = _page(_json(200, [ON]), {_ask(ON): _outcome(ON)})
    ok, lines = run(URL, fetch, expected=[ON, QC])
    assert not ok and any(QC["id"] in line and "missing" in line for line in lines)


@pytest.mark.parametrize("field,value", [("question", "How much vacation?"), ("record_id", "bc-worker"),
                                         ("check", "validator"),
                                         ("expect", {**QC["expect"], "reason_code": "NOT_COVERED"})])
def test_a_page_entry_that_differs_from_the_repo_file_fails_naming_it(field, value):
    # each of question, record, check and expect is compared (verifier pass 2 on #193, S1)
    changed = {**QC, field: value}
    answers = {_ask(ON): _outcome(ON), _ask(QC): _outcome(QC), _ask(changed): _outcome(QC),
               _key("/api/validator-check", None): _outcome(QC)}
    fetch, _ = _page(_json(200, [ON, changed]), answers)
    ok, lines = run(URL, fetch, expected=[ON, QC])
    assert not ok and any(QC["id"] in line and "differs" in line for line in lines)
    assert lines[-1] == "1 of 2 prepared entries match"  # a differing entry never counts (delta on #193, SF1)


def test_a_duplicated_page_entry_fails():
    fetch, _ = _page(_json(200, [ON, QC, ON]), {_ask(ON): _outcome(ON), _ask(QC): _outcome(QC)})
    ok, lines = run(URL, fetch, expected=[ON, QC])
    assert not ok and any(ON["id"] in line and "more than once" in line for line in lines)


def test_main_never_crashes_on_a_character_the_console_cannot_encode(monkeypatch):
    # a redirected stdout on Windows is cp1252 (delta on #193, E1)
    import io

    import check_prepared
    monkeypatch.setattr(check_prepared, "run", lambda *a, **k: (True, ["FAIL x: '→ 中'"]))
    buffer = io.BytesIO()
    monkeypatch.setattr(sys, "stdout", io.TextIOWrapper(buffer, encoding="cp1252"))
    assert main(["https://demo.example.invalid"]) == 0
    sys.stdout.flush()
    assert b"\\u2192" in buffer.getvalue()


def test_an_extra_page_entry_fails_naming_it():
    fetch, _ = _page(_json(200, [ON, QC]), {_ask(ON): _outcome(ON), _ask(QC): _outcome(QC)})
    ok, lines = run(URL, fetch, expected=[ON])
    assert not ok and any(QC["id"] in line and "not in" in line for line in lines)


def test_the_summary_counts_against_the_repo_list():
    fetch, _ = _page(_json(200, [ON]), {_ask(ON): _outcome(ON)})
    ok, lines = run(URL, fetch, expected=[ON, QC])
    assert lines[-1] == "1 of 2 prepared entries match"


def test_a_page_list_equal_to_the_repo_file_passes():
    fetch, _ = _page(_json(200, [QC, ON]), {_ask(ON): _outcome(ON), _ask(QC): _outcome(QC)})
    assert run(URL, fetch, expected=[ON, QC])[0]


def test_main_compares_with_the_repositorys_prepared_file(monkeypatch):
    import check_prepared
    seen = {}

    def fake_run(url, fetch=None, timeout=None, expected=None):
        seen["expected"] = expected
        return True, []
    monkeypatch.setattr(check_prepared, "run", fake_run)
    assert main(["https://demo.example.invalid"]) == 0
    assert seen["expected"] == json.loads((ROOT / "data" / "demo" / "prepared.json").read_text(encoding="utf-8"))


def test_a_url_that_is_not_https_is_exit_2():
    assert main(["http://demo.example.invalid"]) == 2


def test_the_real_fetch_exits_1_without_a_traceback():
    script = ROOT / "scripts" / "deploy" / "check_prepared.py"
    out = subprocess.run([sys.executable, str(script), "https://127.0.0.1:9", "--timeout", "2"],
                         capture_output=True, text=True, timeout=60, stdin=subprocess.DEVNULL)
    assert out.returncode == 1
    assert "Traceback" not in out.stderr + out.stdout
