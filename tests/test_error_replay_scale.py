"""DESIGN 6.11: error replay at scale. Detection cases (each logged row's right outcome, its logged wrong
response, and wrong responses mutated from the seed's confirmed cells) and non-recurrence replays on the
row's date and on dates outside the home statute's window."""
from pathlib import Path

import pytest

from jurisengine.harness import error_log, replay_scale

ROOT = Path(__file__).resolve().parents[1]
WRONG_KINDS = {"logged", "wrong_section", "sibling_topic", "wrong_jurisdiction", "wrong_code"}


@pytest.fixture(scope="module")
def detection():
    return replay_scale.build_detection(ROOT)


@pytest.fixture(scope="module")
def result():
    return replay_scale.run(ROOT)


def test_at_least_500_cases_in_the_named_kinds(detection):
    replays = replay_scale.build_replays(ROOT)
    assert len(detection) + len(replays) >= 500
    assert {c.kind for c in detection} == WRONG_KINDS | {"right"}
    assert sum(c.kind == "right" for c in detection) == sum(c.kind == "logged" for c in detection) == 25
    assert len(replays) == 25 * 4
    assert len({c.id for c in detection}) == len(detection)


def test_each_wrong_case_differs_from_the_expected_outcome_in_its_named_field(detection):
    rows = {r["id"]: r for r in error_log.load_rows(ROOT / "data" / "errors" / "error_log.jsonl")}
    for c in detection:
        expected = rows[c.row_id]["expected"]
        r = c.response
        if c.kind == "wrong_section":
            assert r["status"] == "answer" and not {x["section_id"] for x in r["citations"]} & set(expected["sections"])
        elif c.kind == "wrong_jurisdiction":
            assert r["jurisdiction"] != expected["jurisdiction"]
        elif c.kind == "wrong_code":
            assert r["status"] == "refusal" and r["reason_code"] != expected["reason_code"]
        elif c.kind == "sibling_topic":
            assert r["status"] == "answer" and not {x["section_id"] for x in r["citations"]} & set(expected["sections"])


def test_mutated_sections_come_from_the_seeds_confirmed_cells(monkeypatch, detection):
    cells = replay_scale.cell_sections(ROOT)
    every = {s for sections in cells.values() for s in sections}
    for c in detection:
        if c.kind in ("wrong_section", "sibling_topic"):
            assert {x["section_id"] for x in c.response["citations"]} <= every
    before = sum(c.kind == "wrong_section" for c in detection)
    extra = {**cells, ("vacation", "CA-ON"): cells[("vacation", "CA-ON")] | {"on-esa-2000:s36(1)"}}
    monkeypatch.setattr(replay_scale, "cell_sections", lambda root: extra)
    after = sum(c.kind == "wrong_section" for c in replay_scale.build_detection(ROOT))
    assert after > before


def test_every_wrong_case_is_scored_wrong_and_every_right_case_right(result):
    assert result["detection_failures"] == []
    by_kind = result["detection"]
    assert by_kind["right"]["scored_right"] == by_kind["right"]["n"] == 25
    for kind in WRONG_KINDS:
        assert by_kind[kind]["scored_wrong"] == by_kind[kind]["n"] > 0
    # EVAL's numbers, pinned (DESIGN 6.11)
    assert {k: by_kind[k]["n"] for k in WRONG_KINDS} == {"logged": 25, "wrong_section": 92, "sibling_topic": 159,
                                                         "wrong_jurisdiction": 72, "wrong_code": 159}
    assert result["replay"] == {"n": 100, "correct": 100} and result["replay_failures"] == []


def test_a_scorer_that_always_says_right_fails_detection(monkeypatch):
    monkeypatch.setattr(replay_scale, "is_right", lambda row, response: True)
    result = replay_scale.run(ROOT, replays=False)
    assert result["detection_failures"]


def test_replays_expect_outside_consolidation_off_the_window(result):
    for c in replay_scale.build_replays(ROOT):
        if c.date_kind == "row_date":
            assert c.expected["status"] in ("answer", "refusal")
        else:
            assert c.expected["reason_code"] == "OUTSIDE_CONSOLIDATION" and c.expected["status"] == "refusal"
    assert result["replay"]["n"] == 100


def test_the_report_states_rates_with_intervals(result):
    text = "\n".join(replay_scale.format_report(result))
    assert "detection" in text and "non-recurrence" in text and "Wilson 95%" in text


def test_the_committed_report_is_this_run_byte_for_byte(result):
    lines = replay_scale.format_report(result)
    committed = (ROOT / "data" / "eval_runs" / "2026-11-16-error-replay" / "report.txt").read_bytes()
    assert committed == ("\n".join(lines) + "\n").encode("utf-8")


def test_no_wrong_section_mutant_comes_from_a_cell_holding_an_expected_section(detection):
    # verifier pass 1 on #197: e004's s63(2) states the amount after 8 years; a section of the expected
    # section's own cell may be a right answer, so it is no wrong-by-construction mutant
    rows = {r["id"]: r for r in error_log.load_rows(ROOT / "data" / "errors" / "error_log.jsonl")}
    cells = replay_scale.cell_sections(ROOT)
    for c in (c for c in detection if c.kind == "wrong_section"):
        exp = rows[c.row_id]["expected"]
        own = set().union(*(s for (t, j), s in cells.items() if j == exp["jurisdiction"] and set(s) & set(exp["sections"])))
        assert not {x["section_id"] for x in c.response["citations"]} & own, c.id


def test_wrong_jurisdiction_answers_use_the_smallest_cell_holding_the_expected_section(detection):
    # e003 asks weekly overtime: s22(1) is in the weekly cell (one section) and the averaging cell
    cells = replay_scale.cell_sections(ROOT)
    e003 = [c for c in detection if c.row_id == "e003" and c.kind == "wrong_jurisdiction"]
    assert {frozenset(x["section_id"] for x in c.response["citations"]) for c in e003} == {
        cells[("overtime_weekly", j)] for j in ("CA", "CA-AB", "CA-BC")}


def test_off_window_dates_lie_outside_the_header_window():
    spans = replay_scale.windows(ROOT)
    rows = {r["id"]: r for r in error_log.load_rows(ROOT / "data" / "errors" / "error_log.jsonl")}
    for c in replay_scale.build_replays(ROOT):
        start, end = spans[rows[c.row_id]["expected"]["jurisdiction"]]
        assert (start <= c.as_of <= end) == (c.date_kind == "row_date"), c.id
