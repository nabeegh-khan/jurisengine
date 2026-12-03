"""DESIGN 5.23: the side-by-side report of an extractive run and an llm_phrased run, read from
the run files only."""
import json

from jurisengine.harness.generator_compare import compare, format_report


def line(qid, status, cited, step=None, jurisdiction="CA-ON", problems=()):
    trace = []
    if step is not None:
        trace.append({"step": "generate", "generator": step.get("generator", "extractive"), "cited": cited, **step})
        trace.append({"step": "validate", "problems": [list(p) for p in problems]})
    return {"question_id": qid, "as_of": "2026-11-12",
            "response": {"status": status, "jurisdiction": jurisdiction, "text": "t",
                         "citations": [{"section_id": c, "citation": c} for c in cited] if status == "answer" else [],
                         "trace": trace}}


JUR = {"on-esa-2000": "CA-ON", "bc-esa-1996": "CA-BC"}

EXTRACTIVE = [
    line("q1", "answer", ["on-esa-2000:s22(1)"], {}),
    line("q2", "answer", ["on-esa-2000:s22(1)"], {}),
    line("q3", "answer", ["on-esa-2000:s22(1)"], {}),
    line("q4", "refusal", []),
]
LLM = [
    line("q1", "answer", ["on-esa-2000:s22(1)"],
         {"generator": "llm_phrased", "answered_by": "llm_phrased", "model": "m", "cost_usd": 0.001}),
    line("q2", "answer", ["on-esa-2000:s22(1)"],
         {"generator": "llm_phrased", "answered_by": "extractive", "model": "m", "fallback": "ungrounded_number"}),
    line("q3", "answer", ["bc-esa-1996:s40(2)"],
         {"generator": "llm_phrased", "answered_by": "extractive", "model": "m", "fallback": "timeout"}),
    line("q4", "refusal", []),
]


def test_counts():
    r = compare(EXTRACTIVE, LLM, JUR)
    assert r["n"] == 4 and r["generated"] == 3
    assert r["by_model"] == 1
    assert r["fallbacks"] == {"ungrounded_number": 1, "timeout": 1}
    assert r["replies"] == 2            # timeout returned no reply
    assert r["rejected"] == 1           # of the replies, rejected by the check
    assert r["bleed"] == {"extractive": 0, "llm_phrased": 1}
    assert r["citation_valid"] == {"extractive": 3, "llm_phrased": 3}
    assert r["same_outcome"] == 3       # q3 cites another section than the extractive run
    assert abs(r["cost_usd"] - 0.001) < 1e-12


def test_report_lines_carry_n_and_rates():
    text = format_report(compare(EXTRACTIVE, LLM, JUR), "m")
    assert "rejection rate: 1/2" in text
    assert "fallback rate: 2/3" in text
    assert "bleed: extractive 0/3, llm_phrased 1/3" in text


def test_question_sets_must_match():
    import pytest
    with pytest.raises(ValueError):
        compare(EXTRACTIVE, LLM[:3], JUR)
    json.dumps(compare(EXTRACTIVE, LLM, JUR))  # the result is plain JSON


def test_citation_validity_counts_citation_invalid_refusals():
    refused = line("q3", "refusal", ["on-esa-2000:s22(1)"],
                   {"generator": "llm_phrased", "answered_by": "llm_phrased", "model": "m"},
                   problems=[("on-esa-2000:s22(1)", "unquoted_citation")])
    refused["response"]["reason_code"] = "CITATION_INVALID"
    r = compare(EXTRACTIVE, LLM[:2] + [refused, LLM[3]], JUR)
    assert r["validated"]["llm_phrased"] == 3
    assert r["citation_valid"]["llm_phrased"] == 2
    assert "llm_phrased 2/3" in format_report(r, "m")



def test_sentence_bleed_and_final_check_are_counted():
    quote = 'ESA 2000, s. 22(1): "an employer shall pay overtime after 44 hours"'
    def served(qid, sentence):
        x = line(qid, "answer", ["on-esa-2000:s22(1)"],
                 {"generator": "llm_phrased", "answered_by": "llm_phrased", "model": "m"})
        x["response"]["text"] = chr(10).join(["Under the law of CA-ON in force on 2026-11-12, the relevant provisions are:",
                                              sentence, quote, "This quotes the statute."])
        return x
    llm = [served("q1", "Unlike British Columbia, overtime starts after 44 hours."),
           served("q2", "You are owed two hours."),
           served("q3", "Overtime starts after 44 hours."), LLM[3]]
    r = compare(EXTRACTIVE, llm, JUR)
    assert r["sentence_bleed"] == 1
    assert r["fails_final_check"] == 2
    text = format_report(r, "m")
    assert "sentence bleed: 1/3" in text and "served sentences failing the final check: 2/3" in text



def test_an_absent_line_before_the_intro_is_not_read_as_a_model_sentence():
    from jurisengine.harness.served_sentences import served_parts
    x = line("q1", "answer", ["on-esa-2000:s22(1)"],
             {"generator": "llm_phrased", "answered_by": "llm_phrased", "model": "m"})
    x["response"]["text"] = chr(10).join([
        "Ontario has no daily overtime rule; the weekly rule applies.",
        "Under the law of CA-ON in force on 2026-11-12, the relevant provisions are:",
        "Overtime starts after 44 hours.",
        'ESA 2000, s. 22(1): "an employer shall pay overtime after 44 hours"',
        "This quotes the statute."])
    assert served_parts(x)[0] == "Overtime starts after 44 hours."
