"""Harness report: slices, PASS/FAIL/SKIP lines, exit status (DESIGN 6.1)."""
from datetime import date

from jurisengine.harness.context import Context, Result
from jurisengine.harness.report import run_harness, slices

AS_OF = date(2026, 11, 12)
SECTIONS = [
    {"id": "on:s22(1)", "jurisdiction": "CA-ON", "in_force_from": date(2020, 1, 1),
     "in_force_to": None, "text": "after 44 hours"},
    {"id": "bc:s35(1)", "jurisdiction": "CA-BC", "in_force_from": date(2020, 1, 1),
     "in_force_to": None, "text": "after 40 hours"},
]


def build(n_on=6, n_bc=6, bc_cites_on=False):
    questions, results = [], []
    for jur, n, sid in (("CA-ON", n_on, "on:s22(1)"), ("CA-BC", n_bc, "bc:s35(1)")):
        for i in range(n):
            qid = f"{jur}-{i}"
            questions.append({"id": qid, "jurisdiction": jur, "expected": "answer",
                              "expected_reason": None, "tier": 1, "probe_pair": f"p{i}",
                              "person_id": None, "employer_id": None, "topic": "overtime"})
    ctx = Context.from_snapshot({
        "section": SECTIONS, "question": questions,
        "question_section": [{"question_id": q["id"],
                              "section_id": "on:s22(1)" if q["jurisdiction"] == "CA-ON" else "bc:s35(1)"}
                             for q in questions]})
    for q in questions:
        sid = "on:s22(1)" if q["jurisdiction"] == "CA-ON" else "bc:s35(1)"
        if bc_cites_on and q["id"] == "CA-BC-0":
            sid = "on:s22(1)"
        results.append(Result(q, {"status": "answer", "jurisdiction": q["jurisdiction"],
                                  "text": "", "citations": [{"section_id": sid, "citation": sid}]},
                              AS_OF))
    return ctx, results


def test_slices_are_overall_jurisdiction_and_topic():
    ctx, results = build(1, 1)
    results[0].question["topic"] = None
    names = [name for name, _ in slices(results)]
    assert names == ["overall", "jurisdiction=CA-BC", "jurisdiction=CA-ON",
                     "topic=none", "topic=overtime"]


def test_clean_run_passes_hard_gates():
    ctx, results = build()
    lines, ok = run_harness(ctx, results)
    assert ok
    assert "PASS contamination overall: 0 (threshold 0, n=12)" in lines
    assert "PASS contamination jurisdiction=CA-BC: 0 (threshold 0, n=6)" in lines
    assert "PASS citation_resolution overall: 1.00 (threshold 1.00, n=12)" in lines
    assert "SKIP groundedness overall: judge not implemented" in lines


def test_contamination_in_one_jurisdiction_fails_the_run():
    ctx, results = build(bc_cites_on=True)
    lines, ok = run_harness(ctx, results)
    assert not ok
    assert "FAIL contamination jurisdiction=CA-BC: 1 (threshold 0, n=6)" in lines
    assert "PASS contamination jurisdiction=CA-ON: 0 (threshold 0, n=6)" in lines


def test_too_few_probes_fails_overall_but_slices_only_need_zero():
    ctx, results = build(3, 3)
    lines, ok = run_harness(ctx, results)
    assert not ok
    assert "FAIL contamination overall: 0 (threshold 0, n=6)" in lines
    assert "PASS contamination jurisdiction=CA-ON: 0 (threshold 0, n=3)" in lines


def test_scored_miss_prints_fail_but_does_not_fail_the_run():
    ctx, results = build()
    ctx.expected = {k: {"zz:none"} for k in ctx.expected}
    lines, ok = run_harness(ctx, results)
    assert ok
    assert "FAIL citation_accuracy overall: 0.00 (threshold 0.80, n=12)" in lines


def test_empty_slice_metric_is_skipped():
    ctx, results = build()
    lines, _ = run_harness(ctx, results)
    assert "SKIP refusal_precision overall: no questions" in lines


def test_no_citations_at_all_fails_the_hard_gate():
    ctx, results = build()
    for r in results:
        r.response["citations"] = []
    lines, ok = run_harness(ctx, results)
    assert not ok
    assert "FAIL citation_resolution overall: none (threshold 1.00, n=0)" in lines


def test_a_probe_needs_both_person_and_employer():
    from jurisengine.harness.gates import is_probe
    assert not is_probe({"person_id": "p1", "employer_id": None, "probe_pair": None})
    assert is_probe({"person_id": "p1", "employer_id": "m1", "probe_pair": None})


def test_contamination_alone_fails_the_run_when_citations_still_resolve():
    ctx, results = build()
    bc0 = next(r for r in results if r.question["id"] == "CA-BC-0")
    bc0.response["jurisdiction"] = "CA-ON"  # resolver picked the wrong jurisdiction
    bc0.response["citations"] = [{"section_id": "on:s22(1)", "citation": "on:s22(1)"}]
    lines, ok = run_harness(ctx, results)
    assert "PASS citation_resolution jurisdiction=CA-BC: 1.00 (threshold 1.00, n=6)" in lines
    assert "FAIL contamination jurisdiction=CA-BC: 1 (threshold 0, n=6)" in lines
    assert not ok


def test_hard_gate_lines_carry_no_low_n_marker_and_name_what_is_missing():
    ctx, results = build(3, 3)
    lines, _ = run_harness(ctx, results)
    assert "PASS contamination jurisdiction=CA-ON: 0 (threshold 0, n=3)" in lines
    ctx2, refusals = build()
    for r in refusals:
        r.response["citations"] = []
    lines2, _ = run_harness(ctx2, refusals)
    assert "SKIP citation_resolution jurisdiction=CA-ON: no citations" in lines2


def test_report_names_the_adapter(tmp_path, capsys):
    from tests.test_harness_cli import answer, write_inputs
    from jurisengine.harness.__main__ import main
    args = write_inputs(tmp_path, [answer(f"q{i}") for i in range(12)])
    main(args + ["--adapter", "in-memory"])
    assert capsys.readouterr().out.splitlines()[0] == "INFO adapter in-memory"
