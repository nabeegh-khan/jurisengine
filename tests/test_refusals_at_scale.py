"""DESIGN 6.10: refusals at scale. At least 1,000 cases in five kinds, each expected code computed from
the data (instrument list, corpus headers, concept rows, the record's facts), answerable controls for
precision, Wilson intervals, the wrong-refusal list, and a cause for each of B-public's wrong refusals."""
import csv
from datetime import date
from pathlib import Path

import pytest

from jurisengine.harness import refusal_cases, refusals

ROOT = Path(__file__).resolve().parents[1]
KINDS = {"not_covered": 396, "out_of_scope": 120, "absent_section": 176, "missing_facts": 176,
         "outside_window": 660}  # NB loaded 17 Nov 2026: 44 x 9 unloaded; 44 x 5 windows x 3


@pytest.fixture(scope="module")
def cases():
    return refusal_cases.build_cases(ROOT)


@pytest.fixture(scope="module")
def result(tmp_path_factory):
    return refusals.run(ROOT, tmp_path_factory.mktemp("refusals-seed"))


def test_at_least_1000_cases_in_five_kinds_none_repeated(cases):
    assert len(cases) == sum(KINDS.values()) == 1528
    assert {k: sum(c.kind == k for c in cases) for k in KINDS} == KINDS
    keys = [(c.text, c.home, c.condition) for c in cases]
    assert len(set(keys)) == len(keys)
    assert all(c.expected_code != "answer" for c in cases)


def test_the_unloaded_jurisdictions_are_computed_from_the_instrument_list_and_the_corpus():
    unloaded = refusal_cases.unloaded_jurisdictions(ROOT)
    assert len(unloaded) == 9  # New Brunswick loaded 17 Nov 2026
    assert "CA-QC" in unloaded and "CA-SK" in unloaded
    assert not {"CA", "CA-ON", "CA-BC", "CA-AB", "CA-NB"} & set(unloaded)


def test_out_of_scope_expected_codes_follow_the_concept_rows(monkeypatch, cases):
    rows = {(r["topic"], r["jurisdiction"]) for r in
            csv.DictReader((ROOT / "data" / "terms" / "concept_scope.csv").open(encoding="utf-8"))}
    concept = {r["text"]: r["concept"] for r in
               csv.DictReader((ROOT / "data" / "refusals" / "out_of_scope.csv").open(encoding="utf-8"))}
    for c in (c for c in cases if c.kind == "out_of_scope"):
        expected = "NOT_COVERED" if (concept[c.text], c.home) in rows else "NO_SUPPORT"
        assert c.expected_code == expected, c
    # the expected code follows the data: drop every concept row and all become NO_SUPPORT
    monkeypatch.setattr(refusal_cases, "_concept_rows", lambda root: set())
    assert {c.expected_code for c in refusal_cases.build_cases(ROOT) if c.kind == "out_of_scope"} == {"NO_SUPPORT"}


def test_absent_sections_are_checked_absent_in_the_home_statute(cases):
    from jurisengine.service.adapters import open_ports
    from jurisengine.service.named_sections import named_sections
    owner = refusal_cases.ingested_instruments(ROOT)
    with open_ports("memory", ROOT / "data" / "corpus", ROOT / "data" / "seed", "en") as ports:
        for c in (c for c in cases if c.kind == "absent_section"):
            (number,) = named_sections(c.text)
            assert all(ports.lookup(f"{i}:s{number}") is None for i in owner[c.home]), c
            assert c.expected_code == "NO_SUPPORT"


def test_outside_window_dates_are_computed_from_the_corpus_headers(cases):
    windows = refusal_cases.windows(ROOT)
    assert windows["CA-BC"] == (date(2026, 11, 3), date(2026, 11, 12))
    for c in (c for c in cases if c.kind == "outside_window"):
        start, end = windows[c.home]
        assert not start <= c.as_of <= end, c
        assert c.expected_code == "OUTSIDE_CONSOLIDATION"
    bc_dates = {c.as_of for c in cases if c.kind == "outside_window" and c.home == "CA-BC"}
    assert bc_dates == {date(2026, 11, 2), date(2026, 11, 13), date(2027, 7, 1)}


def test_missing_facts_expect_the_clarifying_facts_of_each_candidate_rule(cases):
    expected = {c.condition: c.expected_clarify for c in cases if c.kind == "missing_facts"}
    assert expected == {"no_work": ("work_location",), "work_on_bc": ("on_home_base", "bc_connection"),
                        "work_ab_on": ("on_home_base",), "federal_unknown_ab": ("federal_work",)}
    assert {c.expected_code for c in cases if c.kind == "missing_facts"} == {"JURISDICTION_UNRESOLVED"}


def test_controls_are_the_same_wordings_in_homes_with_a_confirmed_cell():
    controls = refusal_cases.build_controls(ROOT)
    assert controls and all(c.expected_code == "answer" for c in controls)
    assert len({(c.text, c.home) for c in controls}) == len(controls)


def test_every_case_is_scored_with_precision_recall_and_intervals(result):
    counts = result["counts"]
    assert counts["cases"] == 1528 and counts["controls"] == len(refusal_cases.build_controls(ROOT))
    for kind in KINDS:
        assert result["by_kind"][kind]["n"] == KINDS[kind]
    lo, hi = result["recall_interval"]
    assert 0 <= lo <= result["recall"] <= hi <= 1
    lo, hi = result["precision_interval"]
    assert 0 <= lo <= result["precision"] <= hi <= 1
    # EVAL's numbers, pinned (DESIGN 6.10)
    assert (counts["correct"], counts["refused"], counts["refused_controls"], counts["controls"]) == (1524, 1532, 4, 166)
    assert len(result["missed"]) == 4 and all(m.startswith("os|") and m.endswith("step retrieve") for m in result["missed"])
    assert {line.split(":")[0].split("|")[2] for line in result["wrong_refusals"]} == {"pub-on-40"}


def test_the_report_lists_wrong_refusals_and_expected_refusals_answered(result):
    text = "\n".join(refusals.format_report(result))
    assert "wrong refusals (expected an answer):" in text
    assert "expected refusals not refused by their own check:" in text
    assert "precision" in text and "recall" in text and "Wilson 95%" in text


def test_each_b_public_wrong_refusal_gets_a_cause_from_its_trace(result):
    causes = result["b_public_wrong"]
    assert len(causes) == 16
    assert {c["cause"] for c in causes} <= {"no topic rule placed it", "placed in its topic; nothing retrieved"}
    assert all(c["note"] for c in causes)


def test_the_committed_report_is_this_run_byte_for_byte(result):
    lines = refusals.format_report(result)
    committed = (ROOT / "data" / "eval_runs" / "2026-11-16-refusals" / "report.txt").read_bytes()
    assert committed == ("\n".join(lines) + "\n").encode("utf-8")


def test_a_refusal_counts_as_correct_only_when_its_own_check_decided_it(result):
    # verifier pass 1 on #196: a NO_SUPPORT from a retrieval miss is not the out-of-scope check firing
    assert refusals.DECIDING_STEP == {"not_covered": {"coverage"}, "out_of_scope": {"topic", "concept_scope"},
                                      "absent_section": {"sections"}, "missing_facts": {"resolve"},
                                      "outside_window": {"window"}}
    assert result["by_kind"]["out_of_scope"].get("other_step") == 4
    assert result["counts"]["correct"] == 1524
