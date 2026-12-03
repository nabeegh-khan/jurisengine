"""DESIGN 6.14 item 3: deterministic yield on the live page, counted without the network (the HTTP call
is a parameter)."""
import json

import pytest

from jurisengine.harness import stability

PREPARED = [{"id": "a", "question": "Q a", "record_id": "r1"},
            {"id": "b", "question": "Q b", "record_id": "r2"},
            {"id": "validator-demo", "check": "validator"}]


def _body(text: str, trace_id: str) -> bytes:
    return json.dumps({"status": "answer", "text": text, "trace_id": trace_id,
                       "meta": {"timings": {"total_ms": int(trace_id)}, "keep": 1}}).encode()


def test_only_the_trace_id_and_timings_are_removed_at_any_depth():
    # the task's definition: trace id and timings excluded; the trace's steps are part of the answer compared
    assert stability.strip({"a": 1, "trace_id": "x", "n": [{"timings": 3, "b": 2}], "trace": [{"step": "resolve"}],
                            "elapsed_ms": 4}) == {"a": 1, "n": [{"b": 2}], "trace": [{"step": "resolve"}],
                                                  "elapsed_ms": 4}


def test_a_changed_trace_step_is_not_identical():
    one = json.dumps({"text": "x", "trace": [{"step": "retrieve", "considered": ["a"]}]}).encode()
    two = json.dumps({"text": "x", "trace": [{"step": "retrieve", "considered": ["b"]}]}).encode()
    assert stability.answer_key(one) != stability.answer_key(two)


def test_answers_differing_only_in_volatile_keys_are_identical():
    assert stability.answer_key(_body("same", "1")) == stability.answer_key(_body("same", "2"))


def test_a_differing_ask_and_a_non_200_ask_are_not_identical():
    replies = {"a": iter([(200, _body("x", "1")), (200, _body("y", "2")), (200, _body("x", "3"))]),
               "b": iter([(200, _body("z", "1")), (500, b"error"), (200, _body("z", "2"))])}

    def call(method, path, body=None):
        if path == "/api/prepared":
            return 200, json.dumps(PREPARED).encode()
        if path == "/api/version":
            return 200, b'{"commit":"abc123"}'
        return next(replies[body["question"][-1]])

    run = stability.measure(call, asks=3)
    rows = {r.id: r for r in run.rows}
    assert [r.id for r in run.rows] == ["a", "b"]  # the validator entry asks nothing
    assert (rows["a"].identical, rows["a"].distinct) == (2, 2)
    assert (rows["b"].identical, rows["b"].distinct, rows["b"].codes) == (2, 1, {200: 2, 500: 1})
    assert (run.identical, run.asks_total, run.commit) == (4, 6, "abc123")


def test_the_record_s_totals_are_its_lines_sums():
    record = (stability.ROOT / "data" / "eval_runs" / "2026-11-17-stability" / "record.txt").read_text(encoding="utf-8")
    parsed = stability.parse_record(record)
    assert parsed["identical"] == sum(r["identical"] for r in parsed["rows"])
    assert parsed["asks"] == sum(r["asks"] for r in parsed["rows"]) == len(parsed["rows"]) * parsed["asks_per_question"]
    assert parsed["commit"] and parsed["date"]


def _fake(replies: dict, prepared=PREPARED, sent: list | None = None):
    def call(method, path, body=None):
        if path == "/api/prepared":
            return 200, json.dumps(prepared).encode()
        if path == "/api/version":
            return 200, b'{"commit":"abc123"}'
        if sent is not None:
            sent.append(body)
        return next(replies[body["question"][-1]])
    return call


def test_a_failed_first_ask_does_not_zero_the_question():
    # verifier pass 1 on #208: the reference is the first HTTP 200 answer
    replies = {"a": iter([(500, b"error"), (200, _body("x", "1")), (200, _body("x", "2"))]),
               "b": iter([(200, _body("z", "1"))] * 3)}
    row = {r.id: r for r in stability.measure(_fake(replies), asks=3).rows}["a"]
    assert (row.identical, row.distinct) == (2, 1)


def test_a_200_body_that_is_not_json_is_not_identical_and_does_not_stop_the_run():
    replies = {"a": iter([(200, _body("x", "1")), (200, b"<html>"), (200, _body("x", "2"))]),
               "b": iter([(200, _body("z", "1"))] * 3)}
    run = stability.measure(_fake(replies), asks=3)
    assert {r.id: r.identical for r in run.rows} == {"a": 2, "b": 3}


def test_only_the_fields_the_page_sends_are_posted():
    # verifier pass 1 on #208: the request model forbids extra fields (web/app.py AnswerBody)
    prepared = [{"id": "a", "question": "Q a", "record_id": "r1", "as_of": "2026-11-12", "lang": "en",
                 "label": "x", "expect": {}}, {"id": "b", "question": "Q b", "location": "Halifax"}]
    sent: list = []
    replies = {"a": iter([(200, _body("x", "1"))]), "b": iter([(200, _body("z", "1"))])}
    stability.measure(_fake(replies, prepared, sent), asks=1)
    assert sent == [{"question": "Q a", "record_id": "r1"}, {"question": "Q b", "location": "Halifax"}]


def test_the_record_adds_up_row_by_row():
    record = (stability.ROOT / "data" / "eval_runs" / "2026-11-17-stability" / "record.txt").read_text(encoding="utf-8")
    parsed = stability.parse_record(record)
    for row in parsed["rows"]:
        assert sum(row["codes"].values()) == row["asks"] == parsed["asks_per_question"]
        assert row["identical"] <= row["codes"].get(200, 0)
    answered = sum(1 for row in parsed["rows"] if row["distinct"])  # a reference answer
    assert parsed["repeats_identical"] == parsed["identical"] - answered
    assert parsed["repeats"] == parsed["asks"] - answered


def test_repeats_leave_out_one_ask_per_answered_question_only():
    # delta check on #208: a question that never gets a 200 has no reference, so all its asks are repeats
    from datetime import datetime
    replies = {"a": iter([(200, _body("x", "1")), (200, _body("x", "2")), (200, _body("y", "3"))]),
               "b": iter([(500, b"e")] * 3)}
    lines = stability.record_lines(stability.measure(_fake(replies), asks=3), "http://x", datetime(2026, 11, 17))
    parsed = stability.parse_record("\n".join(lines) + "\n")
    assert (parsed["asks"], parsed["identical"], parsed["repeats"], parsed["repeats_identical"]) == (6, 2, 5, 1)


def test_an_entry_with_a_record_sends_no_location():
    # delta check on #208: the page sends record_id when the entry has one, else location
    prepared = [{"id": "a", "question": "Q a", "record_id": "r1", "location": "Halifax"}]
    sent: list = []
    stability.measure(_fake({"a": iter([(200, _body("x", "1"))])}, prepared, sent), asks=1)
    assert sent == [{"question": "Q a", "record_id": "r1"}]


def test_a_question_whose_200s_are_never_json_has_no_reference_and_all_its_asks_are_repeats():
    # verifier pass 2 on #208: "answered" means a reference answer, in the code, the DESIGN and the record test
    from datetime import datetime
    replies = {"a": iter([(200, b"<html>")] * 3), "b": iter([(200, _body("z", "1"))] * 3)}
    lines = stability.record_lines(stability.measure(_fake(replies), asks=3), "http://x", datetime(2026, 11, 17))
    parsed = stability.parse_record("\n".join(lines) + "\n")
    # a: no reference, so its 3 asks are all repeats; b: 2 repeats beside its reference
    assert (parsed["identical"], parsed["repeats"], parsed["repeats_identical"]) == (3, 5, 2)


def test_each_question_line_names_the_generator_of_its_answers():
    # verifier pass 2 on #208: the page may switch to the model-phrased generator; the record must say which ran
    from datetime import datetime
    body = json.dumps({"text": "x", "generator": "extractive", "trace_id": "1"}).encode()
    replies = {"a": iter([(200, body)] * 2), "b": iter([(200, body)] * 2)}
    lines = stability.record_lines(stability.measure(_fake(replies), asks=2), "http://x", datetime(2026, 11, 17))
    parsed = stability.parse_record("\n".join(lines) + "\n")
    assert [row["generators"] for row in parsed["rows"]] == [["extractive"], ["extractive"]]


def test_a_version_page_that_is_not_json_does_not_stop_the_run():
    def call(method, path, body=None):
        if path == "/api/version":
            return 200, b"<html>"
        return _fake({"a": iter([(200, _body("x", "1"))]), "b": iter([(200, _body("z", "1"))])})(method, path, body)
    assert stability.measure(call, asks=1).commit == "unknown"


@pytest.mark.parametrize("body", [b"[1]", b'"text"', b"null", b"3"])
def test_a_json_body_that_is_not_an_object_is_not_identical_and_does_not_stop_the_run(body):
    # verifier pass 3 on #208: valid JSON that is not an object crashed the generator read
    replies = {"a": iter([(200, _body("x", "1")), (200, body), (200, _body("x", "2"))]),
               "b": iter([(200, body)] * 3)}
    rows = {r.id: r for r in stability.measure(_fake(replies), asks=3).rows}
    assert (rows["a"].identical, rows["b"].identical, rows["b"].distinct) == (2, 0, 0)
    # delta check on #208: the record line tells this from a refusal before drafting by its 0 distinct answers
    from datetime import datetime
    run = stability.measure(_fake({"a": iter([(200, _body("x", "1"))] * 3), "b": iter([(200, body)] * 3)}), asks=3)
    line = [l for l in stability.record_lines(run, "http://x", datetime(2026, 11, 17)) if l.startswith("question b:")]
    assert line == ["question b: asks 3; http 200 x3; generator none; distinct answers 0; identical to the reference 0"]
