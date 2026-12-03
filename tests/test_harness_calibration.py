"""Coverage and risk, refusals, false premise, error replay and jurisdiction bleed (DESIGN 6.4)."""
from datetime import date

import pytest

from jurisengine.harness.calibration import (coverage_risk, f1, false_premise, jurisdiction_bleed,
                                             replay_detection)
from jurisengine.harness.context import Context, Result
from jurisengine.harness.labels import Labels, Premise
from jurisengine.harness.scored import error_replay

AS_OF = date(2026, 11, 12)
SECTIONS = {
    "on:s22(1)": {"id": "on:s22(1)", "jurisdiction": "CA-ON", "text": "44 hours",
                  "in_force_from": date(2001, 1, 1), "in_force_to": None},
    "bc:s40": {"id": "bc:s40", "jurisdiction": "CA-BC", "text": "8 hours",
               "in_force_from": date(1996, 1, 1), "in_force_to": None},
}


def question(qid, person=None, employer=None, pair=None, expected="answer", reason=None):
    return {"id": qid, "jurisdiction": "CA-ON", "person_id": person, "employer_id": employer,
            "probe_pair": pair, "expected": expected, "expected_reason": reason, "tier": 1}


def answer(q, sid="on:s22(1)", **extra):
    return Result(q, {"status": "answer", "jurisdiction": "CA-ON",
                      "citations": [{"section_id": sid}], **extra}, AS_OF)


def refusal(q, reason):
    return Result(q, {"status": "refusal", "reason_code": reason, "citations": []}, AS_OF)


def ctx(questions, errors=None):
    return Context(sections=SECTIONS, questions={q["id"]: q for q in questions},
                   expected={q["id"]: {"on:s22(1)"} for q in questions}, errors=errors or {})


def empty_labels(**kw):
    base = {"items": {}, "premises": {}, "replay_wrong": [], "judge": {}, "hand": {}}
    return Labels(**(base | kw))


def test_bleed_counts_only_answers_to_fact_resolved_probes():
    facts = question("qa", person="p1", employer="e1", pair="pair-1")
    override = question("qb", pair="pair-1")  # jurisdiction override: tautological, excluded
    facts_refused = question("qc", person="p1", employer="e1")
    results = [answer(facts, "bc:s40"), answer(override, "bc:s40"),
               refusal(facts_refused, "NO_SUPPORT")]
    bled, n, by_pair = jurisdiction_bleed(ctx([facts, override, facts_refused]), results)
    assert (bled, n) == (1, 1)
    assert by_pair == {"pair-1": (1, 1)}


def test_bleed_is_zero_when_fact_resolved_answers_stay_in_jurisdiction():
    facts = question("qa", person="p1", employer="e1")
    assert jurisdiction_bleed(ctx([facts]), [answer(facts)])[:2] == (0, 1)


def test_replay_detection_and_non_recurrence_are_separate_scores():
    q1 = question("q1")
    c = ctx([q1], errors={"q1": [{"id": "err01"}]})
    wrong = {"error_id": "err01", "question_id": "q1", "as_of": "2026-11-12",
             "response": {"status": "answer", "citations": [{"section_id": "bc:s40"}]}}
    looks_right = wrong | {"response": {"status": "answer",
                                        "citations": [{"section_id": "on:s22(1)"}]}}
    assert replay_detection(c, empty_labels(replay_wrong=[wrong, looks_right])) == (1, 2)
    today = error_replay(c, [answer(q1)])
    assert (today.value, today.n) == (1.0, 1)


def test_coverage_and_selective_risk_pair():
    q1, q2, q3, q4 = question("q1"), question("q2"), question("q3"), question("q4")
    results = [answer(q1), answer(q2, "bc:s40"), answer(q3, "bc:s40"), refusal(q4, "NO_SUPPORT")]
    assert coverage_risk(ctx([q1, q2, q3, q4]), results) == ((3, 4), (2, 3))  # 2 of 3 wrong


def test_f1_is_the_harmonic_mean_or_none():
    assert f1(0.5, 1.0) == pytest.approx(2 / 3)
    assert f1(None, 1.0) is None
    assert f1(0.0, 0.0) == 0.0


def test_false_premise_detection_both_ways():
    false_q = question("qf", expected="refusal", reason="FALSE_PREMISE")
    false_missed = question("qm", expected="refusal", reason="FALSE_PREMISE")
    true_q, true_flagged = question("qt"), question("qx")
    results = [refusal(false_q, "FALSE_PREMISE"), answer(false_missed),
               answer(true_q), answer(true_flagged, premise="corrected")]
    premises = {"qf": Premise("qf", True, "qt", 1), "qm": Premise("qm", True, "qx", 2),
                "qt": Premise("qt", False, "qf", 1), "qx": Premise("qx", False, "qm", 2)}
    scores = false_premise(results, empty_labels(premises=premises))
    assert scores == {"precision": (1, 2), "recall": (1, 2), "true_premise": (1, 2)}


def test_a_refused_true_premise_twin_is_not_identified():
    true_refused = question("qt")
    premises = {"qt": Premise("qt", False, None, 1)}
    scores = false_premise([refusal(true_refused, "NO_SUPPORT")], empty_labels(premises=premises))
    assert scores["true_premise"] == (0, 1)


def test_premise_flags_on_questions_without_a_premise_row_are_false_positives():
    fp01 = question("fp01", expected="refusal", reason="FALSE_PREMISE")
    fl01 = question("fl01", expected="refusal", reason="NOT_COVERED")
    results = [refusal(fp01, "FALSE_PREMISE"), refusal(fl01, "FALSE_PREMISE")]
    premises = {"fp01": Premise("fp01", True, None, 1)}
    assert false_premise(results, empty_labels(premises=premises))["precision"] == (1, 2)


def test_replay_detection_counts_wrong_responses_marked_wrong():
    q1 = question("q1")
    c = ctx([q1], errors={"q1": [{"id": "err01"}]})
    wrong = {"error_id": "err01", "question_id": "q1",
             "response": {"status": "answer", "citations": [{"section_id": "bc:s40"}]}}
    right = wrong | {"response": {"status": "answer", "citations": [{"section_id": "on:s22(1)"}]}}
    assert replay_detection(c, empty_labels(replay_wrong=[wrong, wrong, right])) == (2, 3)


@pytest.mark.parametrize("person, employer", [("p1", None), (None, "e1")])
def test_bleed_needs_both_person_and_employer(person, employer):
    q = question("qa", person=person, employer=employer, pair="pair-1")
    assert jurisdiction_bleed(ctx([q]), [answer(q, "bc:s40")])[:2] == (0, 0)


def test_an_unknown_section_counts_as_bleed():
    q = question("qa", person="p1", employer="e1")
    assert jurisdiction_bleed(ctx([q]), [answer(q, "zz:s1")])[:2] == (1, 1)


def test_probe_pair_bleed_lines_carry_a_wilson_interval():
    from jurisengine.harness.calibration import _bleed_lines
    q = question("qa", person="p1", employer="e1", pair="pair-1")
    lines, ok = _bleed_lines(ctx([q]), [answer(q, "bc:s40")])
    assert not ok
    assert "INFO jurisdiction_bleed probe_pair=pair-1: 1 (n=1) [0.21, 1.00]" in lines
