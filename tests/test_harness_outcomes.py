"""Coverage beside accuracy (S5c, DESIGN 6.1): every slice reports the four outcome counts."""
from datetime import date

from jurisengine.harness.context import Context, Result
from jurisengine.harness.report import run_harness

AS_OF = date(2026, 11, 12)
SECTION = {"id": "on:s22(1)", "jurisdiction": "CA-ON", "in_force_from": date(2020, 1, 1),
           "in_force_to": None, "text": "after 44 hours"}
OTHER = {"id": "on:s54", "jurisdiction": "CA-ON", "in_force_from": date(2020, 1, 1),
         "in_force_to": None, "text": "notice of termination"}  # resolves, but expected by no question


def question(qid, expected, reason=None):
    return {"id": qid, "jurisdiction": "CA-ON", "expected": expected, "expected_reason": reason,
            "tier": 1, "probe_pair": "", "person_id": None, "employer_id": None, "topic": "overtime"}


def answer_citing(sid):
    return {"status": "answer", "jurisdiction": "CA-ON", "text": "",
            "citations": [{"section_id": sid, "citation": sid}]}


def refusal(code):
    return {"status": "refusal", "jurisdiction": "CA-ON", "text": "", "citations": [], "reason_code": code}


def test_each_slice_reports_answered_and_refused_counts_that_add_up():
    qs = [question("a1", "answer"), question("a2", "answer"), question("a3", "answer"),
          question("r1", "refusal", "NO_SUPPORT"), question("r2", "refusal", "NO_SUPPORT"),
          question("r3", "refusal", "NO_SUPPORT")]
    ctx = Context.from_snapshot({"section": [SECTION, OTHER], "question": qs,
                                 "question_section": [{"question_id": q, "section_id": "on:s22(1)"}
                                                      for q in ("a1", "a2", "a3")]})
    responses = {"a1": answer_citing("on:s22(1)"),  # answered correctly
                 "a2": refusal("NO_SUPPORT"),         # refused wrongly (an answer was expected)
                 "a3": answer_citing("on:s54"),       # answered wrongly: a real section, not an expected one
                 "r1": refusal("NO_SUPPORT"),         # refused correctly
                 "r2": answer_citing("on:s22(1)"),    # answered wrongly (a refusal was expected)
                 "r3": refusal("NOT_COVERED")}        # refused wrongly (another reason code)
    results = [Result(q, responses[q["id"]], AS_OF) for q in qs]
    lines, _ = run_harness(ctx, results)
    want = "INFO outcomes {}: answered_correctly=1 refused_correctly=1 refused_wrongly=2 answered_wrongly=2 (n=6)"
    for name in ("overall", "jurisdiction=CA-ON", "topic=overtime"):
        at = lines.index(want.format(name))
        assert lines[at + 1].split(" ")[2] == f"{name}:"  # its slice's metrics follow it
        assert at == 0 or lines[at - 1].split(" ")[2] != f"{name}:"  # no metric of its slice before it


def test_outcome_line_comes_first_in_its_slice():
    q = question("a1", "answer")
    ctx = Context.from_snapshot({"section": [SECTION], "question": [q],
                                 "question_section": [{"question_id": "a1", "section_id": "on:s22(1)"}]})
    lines, _ = run_harness(ctx, [Result(q, answer_citing("on:s22(1)"), AS_OF)])
    assert lines[0].startswith("INFO outcomes overall:")


def test_a_status_neither_answer_nor_refusal_is_answered_wrongly_even_citing_the_expected_section():
    q = question("a1", "answer")
    ctx = Context.from_snapshot({"section": [SECTION], "question": [q],
                                 "question_section": [{"question_id": "a1", "section_id": "on:s22(1)"}]})
    odd = {**answer_citing("on:s22(1)"), "status": "clarify"}
    lines, _ = run_harness(ctx, [Result(q, odd, AS_OF)])
    assert ("INFO outcomes overall: answered_correctly=0 refused_correctly=0 refused_wrongly=0 "
            "answered_wrongly=1 (n=1)") in lines


def test_each_slice_counts_only_its_own_results():
    on, bc = question("a1", "answer"), {**question("b1", "answer"), "jurisdiction": "CA-BC"}
    ctx = Context.from_snapshot({"section": [SECTION], "question": [on, bc],
                                 "question_section": [{"question_id": "a1", "section_id": "on:s22(1)"},
                                                      {"question_id": "b1", "section_id": "on:s22(1)"}]})
    lines, _ = run_harness(ctx, [Result(on, answer_citing("on:s22(1)"), AS_OF), Result(bc, refusal("NO_SUPPORT"), AS_OF)])
    line = "INFO outcomes {}: answered_correctly={} refused_correctly=0 refused_wrongly={} answered_wrongly=0 (n={})"
    assert line.format("overall", 1, 1, 2) in lines
    assert line.format("jurisdiction=CA-ON", 1, 0, 1) in lines
    assert line.format("jurisdiction=CA-BC", 0, 1, 1) in lines
