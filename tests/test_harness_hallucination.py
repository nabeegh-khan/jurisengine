"""Claim labels and hallucination rates (DESIGN 6.4)."""
from datetime import date

import pytest

from jurisengine.harness.claims import split_claims
from jurisengine.harness.context import Context, Result
from jurisengine.harness.hallucination import (answer_level, citation_quality, claim_level,
                                               contradiction, label_claims, severity)
from jurisengine.harness.labels import Item, Labels

AS_OF = date(2026, 11, 12)
S22 = "an employer shall pay overtime pay for each hour of work in excess of 44 hours in each work week"
SECTIONS = {
    "on:s22(1)": {"id": "on:s22(1)", "jurisdiction": "CA-ON", "text": S22,
                  "in_force_from": date(2001, 9, 4), "in_force_to": None},
    "on:s31": {"id": "on:s31", "jurisdiction": "CA-ON", "text": "premium pay hours are not counted",
               "in_force_from": date(2001, 9, 4), "in_force_to": None},
    "on:old": {"id": "on:old", "jurisdiction": "CA-ON", "text": "repealed overtime rule",
               "in_force_from": date(2001, 9, 4), "in_force_to": date(2020, 1, 1)},
    "bc:s40": {"id": "bc:s40", "jurisdiction": "CA-BC", "text": "overtime after 8 hours a day",
               "in_force_from": date(1996, 1, 1), "in_force_to": None},
}
QUESTION = {"id": "q1", "jurisdiction": "CA-ON", "expected": "answer", "expected_reason": None}
LEAD = "Under the law of CA-ON in force on 2026-11-12, the relevant provisions are:"


def ctx():
    return Context(sections=SECTIONS, questions={"q1": QUESTION}, expected={"q1": {"on:s22(1)"}})


def labels(judge=None, accepted=("on:s22",)):
    item = Item("q1", "standard", "Overtime after 44 hours", frozenset(accepted), AS_OF)
    return Labels(items={"q1": item}, premises={}, replay_wrong=[], judge=judge or {}, hand={})


def result(quotes, lead=LEAD):
    """quotes: (section_id, span) pairs; the citation label is the section ID."""
    lines = [lead] + [f'{sid}: "{span}"' for sid, span in quotes]
    lines.append("This quotes the statute and is not legal advice.")
    response = {"status": "answer", "jurisdiction": "CA-ON", "text": "\n".join(lines),
                "citations": [{"section_id": sid, "citation": sid} for sid, _ in quotes]}
    return Result(QUESTION, response, AS_OF)


def reasons(r):
    return [contradiction(ctx(), r, c, AS_OF) for c in split_claims(r.response)]


@pytest.mark.parametrize("quotes, reason", [
    ([("on:s99", "anything")], "section_missing"),
    ([("bc:s40", "overtime after 8 hours a day")], "other_jurisdiction"),
    ([("on:old", "repealed overtime rule")], "not_in_force"),
    ([("on:s22(1)", "in excess of 40 hours")], "number_not_in_cited_text"),
    ([("on:s22(1)", "an employer may pay overtime")], "not_verbatim"),
])
def test_each_quote_rule_contradiction(quotes, reason):
    assert reasons(result(quotes)) == [None, reason]


@pytest.mark.parametrize("lead, reason", [
    ("Under the law of CA-BC in force on 2026-11-12, the relevant provisions are:", "lead_jurisdiction"),
    ("Under the law of CA-ON in force on 2025-01-01, the relevant provisions are:", "lead_date"),
])
def test_lead_line_contradictions(lead, reason):
    assert reasons(result([("on:s22(1)", "in excess of 44 hours")], lead=lead))[0] == reason


def test_rule_beats_judge_and_judge_beats_accepted_section_rule():
    r = result([("bc:s40", "overtime after 8 hours a day"), ("on:s22(1)", "in excess of 44 hours")])
    judged = labels(judge={("q1", 1): "supported", ("q1", 2): "neutral"})
    assert label_claims(ctx(), r, judged) == ["supported", "contradicted", "neutral"]


def test_accepted_section_or_descendant_supported_else_unjudged():
    r = result([("on:s22(1)", "in excess of 44 hours"), ("on:s31", "premium pay hours")])
    assert label_claims(ctx(), r, labels()) == ["supported", "supported", "unjudged"]


def test_unlabelled_question_claims_are_unjudged():
    r = result([("on:s22(1)", "in excess of 44 hours")])
    empty = Labels(items={}, premises={}, replay_wrong=[], judge={}, hand={})
    assert label_claims(ctx(), r, empty) == ["supported", "unjudged"]


def test_unjudged_claims_make_the_standard_rate_a_range():
    per_answer = [["supported", "unjudged"], ["supported", "supported"],
                  ["supported", "contradicted", "neutral"]]
    assert claim_level(per_answer, "strict") == (1, 7)
    assert claim_level(per_answer, "standard_low") == (2, 7)
    assert claim_level(per_answer, "standard_high") == (3, 7)
    assert answer_level(per_answer, "strict") == (1, 3)
    assert answer_level(per_answer, "standard_low") == (1, 3)
    assert answer_level(per_answer, "standard_high") == (2, 3)


def test_severity_buckets_hallucinated_claims_per_answer():
    per_answer = [["supported"], ["neutral"], ["neutral", "contradicted"],
                  ["neutral"] * 4, ["unjudged"]]
    assert severity(per_answer, "standard_low") == {"0": 2, "1": 1, "2": 1, "3+": 1}
    assert severity(per_answer, "standard_high") == {"0": 1, "1": 2, "2": 1, "3+": 1}


def test_citation_recall_and_precision_are_rule_based():
    good = result([("on:s22(1)", "in excess of 44 hours"), ("on:s31", "premium pay hours")])
    bad = result([("on:s31", "premium pay hours")])
    recall, precision = citation_quality([good, bad], labels())
    assert recall == (1, 2)
    assert precision == (1, 3)


def test_report_lines_print_a_range_while_claims_are_unjudged():
    from jurisengine.harness.hallucination import hallucination_lines
    r = result([("on:s22(1)", "in excess of 44 hours"), ("on:s31", "premium pay hours")])
    lines = hallucination_lines(ctx(), [r], labels())
    standard = next(l for l in lines if l.startswith("INFO hallucination_answer_standard overall"))
    assert standard.startswith("INFO hallucination_answer_standard overall: 0.00-1.00 (n=1, unjudged_claims=1) [")
    assert "INFO hallucination_claim_strict overall: 0.00 (n=3) [0.00, 0.79]" in lines
    assert any(l.startswith("INFO hallucination_severity category=standard") for l in lines)
    assert "INFO citation_recall overall: 1.00 (n=1) [0.21, 1.00]" in lines


def test_the_lead_line_is_rule_only_and_never_takes_a_judge_label():
    r = result([("on:s22(1)", "in excess of 44 hours")])
    judged = labels(judge={("q1", 0): "neutral"})
    assert label_claims(ctx(), r, judged)[0] == "supported"


def test_item_as_of_wins_over_the_run_line_as_of():
    """on:old is in force on 2019-06-01 (the run's date) but not on 2026-11-12 (the item's)."""
    r = result([("on:old", "repealed overtime rule")])
    r = Result(r.question, r.response, date(2019, 6, 1))
    assert label_claims(ctx(), r, labels()) == ["supported", "contradicted"]


def test_answer_level_standard_line_names_unjudged_claims():
    from jurisengine.harness.hallucination import hallucination_lines
    r = result([("on:s22(1)", "in excess of 44 hours"), ("on:s31", "premium pay hours")])
    lines = hallucination_lines(ctx(), [r], labels())
    for prefix in ("INFO hallucination_answer_standard", "INFO hallucination_claim_standard"):
        line = next(l for l in lines if l.startswith(prefix + " overall"))
        assert "unjudged_claims=1" in line and "unjudged=" not in line
    severity_line = next(l for l in lines if l.startswith("INFO hallucination_severity overall"))
    assert "0=1 [0.21, 1.00]" in severity_line


def test_both_severity_lines_say_how_unjudged_claims_were_counted():
    from jurisengine.harness.hallucination import hallucination_lines
    r = result([("on:s22(1)", "in excess of 44 hours"), ("on:s31", "premium pay hours")])
    lines = [l for l in hallucination_lines(ctx(), [r], labels())
             if l.startswith("INFO hallucination_severity overall")]
    assert lines[0].endswith("(standard, unjudged as supported, n=1)")
    assert lines[1].endswith("(standard, unjudged as neutral, n=1)")
