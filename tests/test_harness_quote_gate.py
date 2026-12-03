"""Quote verbatim is a hard harness gate (S5a, DESIGN 6.1)."""
from datetime import date

from jurisengine.harness.context import Context, Result
from jurisengine.harness.report import run_harness

AS_OF = date(2026, 11, 12)
TEXT = "an employer shall pay overtime for each hour worked in excess of 44 hours in each work week."
SECTION = {"id": "on:s22(1)", "jurisdiction": "CA-ON", "in_force_from": date(2020, 1, 1),
           "in_force_to": None, "text": TEXT}
Q = {"id": "q1", "jurisdiction": "CA-ON", "expected": "answer", "expected_reason": None, "tier": 1,
     "probe_pair": "", "person_id": None, "employer_id": None, "topic": "overtime"}


def run(quoted):
    ctx = Context.from_snapshot({"section": [SECTION], "question": [Q],
                                 "question_section": [{"question_id": "q1", "section_id": "on:s22(1)"}]})
    response = {"status": "answer", "jurisdiction": "CA-ON", "text": f's. 22(1): "{quoted}"',
                "citations": [{"section_id": "on:s22(1)", "citation": "s. 22(1)"}]}
    return run_harness(ctx, [Result(Q, response, AS_OF)])


def test_a_verbatim_quote_passes_the_gate():
    lines, _ = run(TEXT)
    assert "PASS quote_verbatim overall: 0 (threshold 0, n=1)" in lines


def test_a_padded_quote_fails_the_run():
    lines, ok = run(TEXT + " Managers get double time.")
    assert not ok
    assert "FAIL quote_verbatim overall: 1 (threshold 0, n=1)" in lines


def test_an_all_refusal_run_passes_overall_with_n_0_and_skips_other_slices():
    ctx = Context.from_snapshot({"section": [SECTION], "question": [Q],
                                 "question_section": [{"question_id": "q1", "section_id": "on:s22(1)"}]})
    refusal = {"status": "refusal", "jurisdiction": "CA-ON", "text": "", "citations": [], "reason_code": "NO_SUPPORT"}
    lines, _ = run_harness(ctx, [Result(Q, refusal, AS_OF)])
    assert "PASS quote_verbatim overall: 0 (threshold 0, n=0)" in lines
    assert "SKIP quote_verbatim jurisdiction=CA-ON: no answers" in lines
    assert "SKIP quote_verbatim topic=overtime: no answers" in lines


def test_two_bad_lines_for_one_section_count_once():
    ctx = Context.from_snapshot({"section": [SECTION], "question": [Q],
                                 "question_section": [{"question_id": "q1", "section_id": "on:s22(1)"}]})
    text = 's. 22(1): "invented one"\ns. 22(1): "invented two"'
    response = {"status": "answer", "jurisdiction": "CA-ON", "text": text,
                "citations": [{"section_id": "on:s22(1)", "citation": "s. 22(1)"}]}
    lines, ok = run_harness(ctx, [Result(Q, response, AS_OF)])
    assert "FAIL quote_verbatim overall: 1 (threshold 0, n=1)" in lines and not ok
