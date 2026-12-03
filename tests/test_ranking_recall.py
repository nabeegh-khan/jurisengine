"""Ranking-only top-three recall (DESIGN 5.33 measurement; EVAL 13 Nov names it as the number a
retrieval change should move): over answered questions, the ranking before the pin (the retrieve
step's `hits`), counted when any, and when every, expected section is in its top three."""
from jurisengine.harness.ranking_recall import recall


def _row(qid, hits, status="answer"):
    trace = [{"step": "retrieve", "pinned": ["x"], "hits": [{"section_id": h, "score": 1.0} for h in hits]}]
    return {"question_id": qid, "response": {"status": status, "trace": trace}}


def test_any_and_every_expected_section_in_the_top_three_are_counted():
    rows = [_row("q1", ["a", "b", "c", "d"]), _row("q2", ["a", "z", "y", "b"]), _row("q3", ["z", "y", "x", "a"])]
    expected = {"q1": {"a", "c"}, "q2": {"a", "b"}, "q3": {"a"}}
    assert recall(rows, expected) == {"any": 2, "every": 1, "n": 3}


def test_refusals_and_questions_without_expected_sections_are_left_out():
    rows = [_row("q1", ["a"]), _row("q2", ["a"], status="refusal"), _row("q3", ["a"])]
    assert recall(rows, {"q1": {"a"}, "q2": {"a"}}) == {"any": 1, "every": 1, "n": 1}
