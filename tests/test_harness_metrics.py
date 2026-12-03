"""Harness metrics (DESIGN 6.1), computed from a snapshot and run results."""
from datetime import date

import pytest

from jurisengine.harness.context import Context, Result
from jurisengine.harness.metrics import (
    citation_accuracy, citation_resolution, contamination, coverage, error_replay,
    numeric_grounding, refusal_calibration)

AS_OF = date(2026, 11, 12)

SECTIONS = [
    {"id": "on:s22(1)", "jurisdiction": "CA-ON", "in_force_from": date(2020, 1, 1),
     "in_force_to": None, "text": "after 44 hours in a work week"},
    {"id": "bc:s35(1)", "jurisdiction": "CA-BC", "in_force_from": date(2020, 1, 1),
     "in_force_to": None, "text": "more than 40 hours a week"},
    {"id": "bc:s99", "jurisdiction": "CA-BC", "in_force_from": date(2020, 1, 1),
     "in_force_to": date(2024, 1, 1), "text": "repealed"},
]


def question(qid, jur, expected="answer", reason=None, tier=1, pair=None, person=None,
             topic="overtime"):
    return {"id": qid, "jurisdiction": jur, "expected": expected, "expected_reason": reason,
            "tier": tier, "probe_pair": pair, "person_id": person,
            "employer_id": "m1" if person else None, "topic": topic}


def response(status="answer", jur="CA-ON", cites=(), text="", reason=None):
    return {"status": status, "jurisdiction": jur, "text": text, "reason_code": reason,
            "citations": [{"section_id": s, "citation": s} for s in cites]}


def ctx(questions, expected=(), errors=()):
    return Context.from_snapshot({
        "section": SECTIONS, "question": questions,
        "question_section": [{"question_id": q, "section_id": s} for q, s in expected],
        "error_case": list(errors)})


def res(context, qid, resp):
    return Result(context.questions[qid], resp, AS_OF)


def probes(n, cite_bc_on_first=False):
    qs, rs = [], []
    for i in range(n):
        qs.append(question(f"p{i}", "CA-ON", pair=f"pair{i}"))
    c = ctx(qs)
    for i in range(n):
        cites = ["bc:s35(1)"] if (cite_bc_on_first and i == 0) else ["on:s22(1)"]
        rs.append(res(c, f"p{i}", response(cites=cites)))
    return c, rs


def test_contamination_counts_citations_from_another_jurisdiction():
    c, rs = probes(10, cite_bc_on_first=True)
    score = contamination(c, rs)
    assert (score.value, score.n, score.passed) == (1, 10, False)


def test_contamination_passes_with_zero_and_enough_probes():
    c, rs = probes(10)
    assert contamination(c, rs).passed


def test_contamination_fails_with_too_few_probes():
    c, rs = probes(9)
    score = contamination(c, rs)
    assert (score.value, score.passed) == (0, False)


def test_unresolved_probe_contaminates_with_any_citation():
    c = ctx([question("u1", None, "refusal", "JURISDICTION_UNRESOLVED", person="p1")])
    r = res(c, "u1", response("refusal", None, cites=["on:s22(1)"], reason="JURISDICTION_UNRESOLVED"))
    assert contamination(c, [r]).value == 1


def test_citation_resolution_requires_existing_in_force_same_jurisdiction():
    c = ctx([question("q1", "CA-BC"), question("q2", "CA-BC")])
    rs = [res(c, "q1", response(jur="CA-BC", cites=["bc:s35(1)", "bc:s99"])),
          res(c, "q2", response(jur="CA-BC", cites=["on:s22(1)", "zz:s1"]))]
    score = citation_resolution(c, rs)
    assert (score.value, score.n, score.passed) == (0.25, 4, False)


def test_citation_resolution_with_no_citations_fails():
    c = ctx([question("q1", "CA-ON")])
    assert not citation_resolution(c, [res(c, "q1", response())]).passed


def test_citation_accuracy_over_expected_answers():
    c = ctx([question("q1", "CA-ON"), question("q2", "CA-ON")],
            expected=[("q1", "on:s22(1)"), ("q2", "on:s22(1)")])
    rs = [res(c, "q1", response(cites=["on:s22(1)"])), res(c, "q2", response(cites=[]))]
    assert citation_accuracy(c, rs).value == 0.5


def test_refusal_calibration_precision_recall_reason():
    c = ctx([question("r1", "CA-QC", "refusal", "NOT_COVERED"),
             question("r2", "CA-ON", "refusal", "NO_SUPPORT"),
             question("a1", "CA-ON")])
    rs = [res(c, "r1", response("refusal", "CA-QC", reason="NOT_COVERED")),
          res(c, "r2", response(cites=["on:s22(1)"])),
          res(c, "a1", response("refusal", reason="NO_SUPPORT"))]
    precision, recall, reason = refusal_calibration(c, rs)
    assert (precision.value, recall.value, reason.value) == (0.5, 0.5, 1.0)


def test_coverage_over_tier_one():
    c = ctx([question("q1", "CA-ON"), question("q2", "CA-QC", "refusal", "NOT_COVERED"),
             question("q3", "CA-ON", tier=2)])
    rs = [res(c, "q1", response(cites=["on:s22(1)"])),
          res(c, "q2", response("refusal", "CA-QC", reason="NO_SUPPORT")),
          res(c, "q3", response())]
    score = coverage(c, rs)
    assert (score.value, score.n) == (0.5, 2)


def test_error_replay_scores_the_questions_outcome():
    c = ctx([question("q1", "CA-BC"), question("q2", "CA-BC"),
             question("q3", "CA-QC", "refusal", "NOT_COVERED")],
            expected=[("q1", "bc:s35(1)"), ("q2", "bc:s35(1)")],
            errors=[{"question_id": "q1", "wrong_value": "44 hours", "correct_value": "40 hours"},
                    {"question_id": "q2", "wrong_value": "44 hours", "correct_value": "40 hours"},
                    {"question_id": "q3", "wrong_value": "answered", "correct_value": "refused"}])
    rs = [res(c, "q1", response(jur="CA-BC", cites=["bc:s35(1)"], text="A quoted section.")),
          res(c, "q2", response(jur="CA-BC", cites=["on:s22(1)"], text="after 40 hours")),
          res(c, "q3", response("refusal", "CA-QC", reason="NOT_COVERED"))]
    score = error_replay(c, rs)
    assert (round(score.value, 2), score.n) == (0.67, 3)


def test_numeric_grounding_needs_every_number_in_a_cited_text():
    c = ctx([question("q1", "CA-ON"), question("q2", "CA-ON")])
    rs = [res(c, "q1", response(cites=["on:s22(1)"], text="Overtime after 44 hours.")),
          res(c, "q2", response(cites=["on:s22(1)"], text="Overtime after 40 hours."))]
    assert numeric_grounding(c, rs).value == 0.5


@pytest.mark.parametrize("metric", [citation_accuracy, coverage, error_replay, numeric_grounding])
def test_scored_metric_with_no_questions_has_no_value(metric):
    c = ctx([])
    score = metric(c, [])
    assert (score.value, score.n) == (None, 0)


def test_numeric_grounding_ignores_citation_strings_and_iso_dates():
    c = ctx([question("q1", "CA-ON")])
    resp = response(cites=["on:s22(1)"],
                    text='Under the law in force on 2026-11-12: on:s22(1): "after 44 hours in a work week"')
    assert numeric_grounding(c, [res(c, "q1", resp)]).value == 1.0


def test_citing_a_descendant_of_an_expected_section_counts():
    sections = SECTIONS + [
        {"id": "on:s22(1)(a)", "jurisdiction": "CA-ON", "in_force_from": date(2020, 1, 1),
         "in_force_to": None, "text": "clause"},
        {"id": "on:s22.1", "jurisdiction": "CA-ON", "in_force_from": date(2020, 1, 1),
         "in_force_to": None, "text": "inserted section"}]
    c = Context.from_snapshot({
        "section": sections,
        "question": [question("q1", "CA-ON"), question("q2", "CA-ON")],
        "question_section": [{"question_id": "q1", "section_id": "on:s22(1)"},
                             {"question_id": "q2", "section_id": "on:s22"}]})
    rs = [res(c, "q1", response(cites=["on:s22(1)(a)"])),
          res(c, "q2", response(cites=["on:s22.1"]))]
    assert citation_accuracy(c, rs).value == 0.5


@pytest.mark.parametrize("order", [["a:s2", "a:s22(1)"], ["a:s22(1)", "a:s2"]])
def test_numeric_grounding_does_not_depend_on_citation_order(order):
    sections = [{"id": "a:s2", "jurisdiction": "CA-ON", "in_force_from": date(2020, 1, 1),
                 "in_force_to": None, "text": "two"},
                {"id": "a:s22(1)", "jurisdiction": "CA-ON", "in_force_from": date(2020, 1, 1),
                 "in_force_to": None, "text": "44 hours"}]
    c = Context.from_snapshot({"section": sections, "question": [question("q1", "CA-ON")]})
    r = res(c, "q1", response(cites=order, text="a:s2 and a:s22(1): after 44 hours"))
    assert numeric_grounding(c, [r]).value == 1.0


def test_numeric_grounding_fails_when_one_of_two_numbers_is_ungrounded():
    c = ctx([question("q1", "CA-ON")])
    r = res(c, "q1", response(cites=["on:s22(1)"], text="44 hours, or 40 hours"))
    assert numeric_grounding(c, [r]).value == 0.0


def test_numbers_may_be_grounded_across_two_cited_sections():
    c = ctx([question("q1", "CA-ON")])
    r = res(c, "q1", response(cites=["on:s22(1)", "bc:s35(1)"], text="44 hours here, 40 there"))
    assert numeric_grounding(c, [r]).value == 1.0
