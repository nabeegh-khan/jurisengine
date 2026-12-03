"""DESIGN 6.14 item 2: the audit pass rate. A served answer passes only when every check (a) to (g)
holds; each failing check is named; refusals are not counted."""
from datetime import date
from pathlib import Path

import pytest

from jurisengine.harness import audit_rate
from jurisengine.harness.context import Context, Result

ROOT = Path(__file__).resolve().parents[1]
AS_OF = date(2026, 11, 12)
QUOTE = "an employer shall pay overtime pay of at least one and one-half times the regular rate for each hour over 44"
SECTIONS = {
    "on:s22(1)": {"id": "on:s22(1)", "jurisdiction": "CA-ON", "text": QUOTE,
                  "in_force_from": date(2001, 9, 4), "in_force_to": None},
    "bc:s40": {"id": "bc:s40", "jurisdiction": "CA-BC", "text": "an employer must pay an employee who works over 40 hours",
               "in_force_from": date(1996, 1, 1), "in_force_to": None},
    "on:old": {"id": "on:old", "jurisdiction": "CA-ON", "text": QUOTE,
               "in_force_from": date(2001, 9, 4), "in_force_to": date(2020, 1, 1)},
}
QUESTION = {"id": "q1", "jurisdiction": "CA-ON"}


def _ctx() -> Context:
    return Context(sections=SECTIONS, questions={"q1": QUESTION})


def _answer(text: str, cites: list[str], jurisdiction: str = "CA-ON", status: str = "answer",
            hits: list[str] | None = None) -> Result:
    """A served response; its trace's retrieve step lists `hits` (default: the cited sections), as the pipeline's does."""
    citations = [{"section_id": s, "citation": f"ESA {s}"} for s in cites]
    trace = [{"step": "retrieve", "pinned": [], "hits": [{"section_id": s, "score": 1.0} for s in
                                                         (cites if hits is None else hits)]}]
    return Result(QUESTION, {"status": status, "jurisdiction": jurisdiction, "text": text, "citations": citations,
                             "trace": trace}, AS_OF)


GOOD = f'Overtime after 44 hours.\nESA on:s22(1): "{QUOTE}"'


def test_a_quoted_grounded_resolving_answer_passes_every_check():
    assert audit_rate.failed_checks(_ctx(), _answer(GOOD, ["on:s22(1)"])) == []


@pytest.mark.parametrize("result, check", [
    (_answer("Overtime is owed.", []), "cites"),
    (_answer(GOOD.replace("on:s22(1)", "on:old"), ["on:old"]), "resolves"),
    (_answer(GOOD, ["on:s22(1)"], jurisdiction="CA-BC"), "resolves"),
    (_answer(GOOD + '\nESA bc:s40: "an employer must pay an employee who works over 40 hours"',
             ["on:s22(1)", "bc:s40"], jurisdiction="CA-BC"), "jurisdiction"),
    (_answer(GOOD.replace("Overtime after 44 hours.", "Overtime after 45 hours."), ["on:s22(1)"]), "grounded"),
    (_answer("Overtime after 44 hours.", ["on:s22(1)"]), "quoted"),
    (_answer(GOOD + '\nESA on:s22(1): "an employer shall pay double time for each hour over 44"', ["on:s22(1)"]),
     "verbatim"),
])
def test_each_failing_check_is_named(result, check):
    assert check in audit_rate.failed_checks(_ctx(), result)


def test_refusals_are_not_counted():
    refusal = _answer("", [], status="refusal")
    passed, served, failures = audit_rate.tally(_ctx(), [refusal, _answer(GOOD, ["on:s22(1)"])])
    assert (passed, served) == (1, 1) and failures == {}


def test_a_failing_answer_is_listed_with_its_checks():
    bad = _answer("Overtime after 44 hours.", ["on:s22(1)"])
    passed, served, failures = audit_rate.tally(_ctx(), [bad])
    assert (passed, served) == (0, 1) and failures == {"q1": ["quoted"]}


def test_the_committed_report_equals_the_run_byte_for_byte():
    committed = (ROOT / "data" / "eval_runs" / "2026-11-17-audit" / "report.txt").read_text(encoding="utf-8")
    assert "\n".join(audit_rate.report_lines(ROOT)) + "\n" == committed


def test_a_citation_from_another_jurisdiction_fails_c_alone():
    # verifier pass 1 on #208: no case made (c) fail by itself
    bc = _answer('Overtime after 40 hours.\nESA bc:s40: "an employer must pay an employee who works over 40 hours"',
                 ["bc:s40"], jurisdiction="CA-BC")
    assert audit_rate.failed_checks(_ctx(), bc) == ["jurisdiction"]


def test_a_question_with_no_expected_jurisdiction_fails_c_on_any_citation():
    r = _answer(GOOD, ["on:s22(1)"])
    unresolved = Result({"id": "q2", "jurisdiction": None}, r.response, AS_OF)
    assert audit_rate.failed_checks(_ctx(), unresolved) == ["jurisdiction"]


@pytest.mark.parametrize("own_text", ["", None])
def test_a_lead_in_with_no_own_text_is_checked_against_its_descendants(own_text):
    # verifier pass 1 on #208: the pipeline quotes provision_text for such a section (DESIGN 5.29)
    sections = dict(SECTIONS)
    sections["on:s67.2"] = {"id": "on:s67.2", "jurisdiction": "CA-ON", "text": own_text,
                            "in_force_from": date(2021, 12, 2), "in_force_to": None}
    sections["on:s67.2(1)"] = {"id": "on:s67.2(1)", "jurisdiction": "CA-ON", "text": QUOTE,
                               "in_force_from": date(2021, 12, 2), "in_force_to": None}
    ctx = Context(sections=sections, questions={"q1": QUESTION})
    lead_in = _answer(f'Overtime after 44 hours.\nESA on:s67.2: "{QUOTE}"', ["on:s67.2"])
    explained = Result(QUESTION, {**lead_in.response, "trace": [{"step": "explain", "section": "on:s67.2"}]}, AS_OF)
    assert audit_rate.failed_checks(ctx, explained) == []


def test_the_section_explanation_the_pipeline_serves_passes_the_audit():
    from jurisengine.service.adapters import open_ports
    from jurisengine.service.cli import response_dict
    from jurisengine.service.generators import generator_named
    from jurisengine.service.locale import load_locale
    from jurisengine.service.pipeline import Request, answer
    from jurisengine.snapshot import build_snapshot

    corpus, seed = ROOT / "data" / "corpus", ROOT / "data" / "seed"
    with open_ports("memory", corpus, seed, "en") as ports:
        outcome = answer(Request("What does s. 67.2 say?", None, None, "CA-ON", AS_OF), ports, load_locale("en"),
                         generator_named("extractive"))
    response = response_dict(outcome, "x", AS_OF)
    assert response["status"] == "answer" and response["citations"]
    ctx = Context.from_snapshot(build_snapshot(corpus, seed))
    assert audit_rate.failed_checks(ctx, Result({"id": "x", "jurisdiction": "CA-ON"}, response, AS_OF)) == []


@pytest.mark.parametrize("question, jurisdiction", [("What does s. 21 say?", "CA-AB"),
                                                    ("What does s. 2.2 say?", "CA-AB")])
def test_an_explanation_of_a_section_with_its_own_text_and_subsections_passes(question, jurisdiction):
    # delta check on #208: the explanation path quotes the section and its in-force descendants (provision_text)
    from jurisengine.service.adapters import open_ports
    from jurisengine.service.cli import response_dict
    from jurisengine.service.generators import generator_named
    from jurisengine.service.locale import load_locale
    from jurisengine.service.pipeline import Request, answer
    from jurisengine.snapshot import build_snapshot

    corpus, seed = ROOT / "data" / "corpus", ROOT / "data" / "seed"
    with open_ports("memory", corpus, seed, "en") as ports:
        outcome = answer(Request(question, None, None, jurisdiction, AS_OF), ports, load_locale("en"),
                         generator_named("extractive"))
    response = response_dict(outcome, "x", AS_OF)
    assert response["status"] == "answer" and any(s.get("step") == "explain" for s in response["trace"])
    ctx = Context.from_snapshot(build_snapshot(corpus, seed))
    assert audit_rate.failed_checks(ctx, Result({"id": "x", "jurisdiction": jurisdiction}, response, AS_OF)) == []


def test_on_the_retrieval_path_a_number_only_in_a_subsection_is_not_grounded():
    sections = dict(SECTIONS)
    sections["on:s22(1)(a)"] = {"id": "on:s22(1)(a)", "jurisdiction": "CA-ON", "text": "after 48 hours",
                                "in_force_from": date(2001, 9, 4), "in_force_to": None}
    ctx = Context(sections=sections, questions={"q1": QUESTION})
    retrieval = _answer(GOOD.replace("Overtime after 44 hours.", "Overtime after 48 hours."), ["on:s22(1)"])
    assert audit_rate.failed_checks(ctx, retrieval) == ["grounded"]
    explained = Result(QUESTION, {**retrieval.response, "trace": [{"step": "explain", "section": "on:s22(1)"}]}, AS_OF)
    assert audit_rate.failed_checks(ctx, explained) == []


def test_a_citation_outside_the_retrieved_set_fails_g():
    # verifier pass 2 on #208: the trace carries the retrieved set, so D3's first check is re-applied
    assert audit_rate.failed_checks(_ctx(), _answer(GOOD, ["on:s22(1)"], hits=["on:old"])) == ["retrieved"]


def test_a_pinned_section_counts_as_retrieved():
    r = _answer(GOOD, ["on:s22(1)"], hits=[])
    pinned = Result(QUESTION, {**r.response, "trace": [{"step": "retrieve", "pinned": ["on:s22(1)"], "hits": []}]},
                    AS_OF)
    assert audit_rate.failed_checks(_ctx(), pinned) == []


def test_on_the_explanation_path_the_retrieved_set_is_the_explained_section():
    r = _answer(GOOD, ["on:s22(1)"])
    named = Result(QUESTION, {**r.response, "trace": [{"step": "explain", "section": "on:s22(1)"}]}, AS_OF)
    other = Result(QUESTION, {**r.response, "trace": [{"step": "explain", "section": "on:s67.2"}]}, AS_OF)
    assert audit_rate.failed_checks(_ctx(), named) == []
    assert "retrieved" in audit_rate.failed_checks(_ctx(), other)


def test_a_response_with_no_trace_fails_g():
    r = _answer(GOOD, ["on:s22(1)"])
    bare = Result(QUESTION, {k: v for k, v in r.response.items() if k != "trace"}, AS_OF)
    assert audit_rate.failed_checks(_ctx(), bare) == ["retrieved"]
