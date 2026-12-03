"""DESIGN 5.23: the model-phrased generator. No test calls the network: every test injects a
recorded-response transport (tests/fixtures/openrouter_reply.json is the shape of a real reply)."""
import json
from datetime import date
from pathlib import Path

import pytest

from jurisengine.service.generator import extractive_answer
from jurisengine.service.llm_client import PINS, ApiError, ApiTimeout
from jurisengine.service.llm_phrased import PROMPT_VERSION, make_llm_phrased
from jurisengine.service.locale import load_locale
from jurisengine.service.memory_ports import MemoryPorts
from jurisengine.service.pipeline import Request, answer
from jurisengine.sim.budget import Budget

ROOT = Path(__file__).resolve().parents[1]
CORPUS = sorted((ROOT / "data" / "corpus").glob("*.txt"))
SEED = ROOT / "data" / "seed"
AS_OF = date(2026, 11, 12)
LOCALE = load_locale("en")
KEY = "sk-or-v1-TESTKEY-never-shown-0123456789"
RECORDED = json.loads((ROOT / "tests" / "fixtures" / "openrouter_reply.json").read_text(encoding="utf-8"))
QUESTION = "How many hours of overtime am I owed after 46 hours this week?"
GOOD = {"answer": "Overtime starts after 44 hours in a work week, so hours past that are paid at "
                  "one and one-half times your regular rate.",
        "cited": ["on-esa-2000:s22(1)"]}


@pytest.fixture(scope="module")
def ports():
    return MemoryPorts.from_files(CORPUS, SEED, "en")


@pytest.fixture(scope="module")
def on_hits(ports):
    return ports.cell_sections("overtime_weekly", "CA-ON", AS_OF)


def reply(content) -> dict:
    """The recorded reply with its message content replaced."""
    body = json.loads(json.dumps(RECORDED))
    body["choices"][0]["message"]["content"] = content if isinstance(content, str) else json.dumps(content)
    return body


class Recorder:
    """A transport that records each request and returns a fixed reply (or raises)."""

    def __init__(self, result):
        self.result, self.calls = result, []

    def __call__(self, payload, headers, timeout):
        self.calls.append({"payload": payload, "headers": headers, "timeout": timeout})
        if isinstance(self.result, Exception):
            raise self.result
        return self.result


def build(transport, tmp_path, cap=5.0, env=None):
    env = {"OPENROUTER_API_KEY": KEY} if env is None else env
    budget = Budget(tmp_path / "costs.json", cap=cap)
    return make_llm_phrased(QUESTION, pin=PINS["haiku"], transport=transport, budget=budget, env=env)


def run(generate, hits):
    return generate(hits, "CA-ON", AS_OF, LOCALE)


# --- a valid reply ---------------------------------------------------------------------------

def test_valid_reply_composes_sentences_and_verbatim_quotes(on_hits, tmp_path):
    draft = run(build(Recorder(reply(GOOD)), tmp_path), on_hits)
    assert draft.cited_ids == ["on-esa-2000:s22(1)"]
    lines = draft.text.split("\n")
    assert lines[0] == LOCALE["answer.intro"].format(jurisdiction_name="Ontario", as_of=AS_OF.isoformat())  # 5.34
    assert lines[1] == GOOD["answer"]
    assert lines[2] == LOCALE["answer.quote"].format(citation=on_hits[0].citation, text=on_hits[0].text)
    assert lines[-1] == LOCALE["answer.disclaimer"]
    assert draft.meta["answered_by"] == "llm_phrased"
    assert draft.meta["model"] == PINS["haiku"].model and draft.meta["prompt"] == PROMPT_VERSION
    assert "fallback" not in draft.meta


def test_request_pins_model_provider_temperature_zero_and_no_fallbacks(on_hits, tmp_path):
    transport = Recorder(reply(GOOD))
    run(build(transport, tmp_path), on_hits)
    payload = transport.calls[0]["payload"]
    assert payload["model"] == PINS["haiku"].model
    assert payload["temperature"] == 0
    assert payload["provider"] == {"order": [PINS["haiku"].provider], "allow_fallbacks": False,
                                   "require_parameters": True}
    assert payload["response_format"] == {"type": "json_object"}
    assert transport.calls[0]["headers"]["Authorization"] == f"Bearer {KEY}"
    assert transport.calls[0]["timeout"] == 20


def test_prompt_holds_only_the_gated_sections(ports, on_hits, tmp_path):
    pinned = {h.section_id for h in on_hits}  # the pipeline drops a found hit already pinned
    hits = on_hits + [h for h in ports.retrieve("overtime hours week", "CA-ON", AS_OF)
                      if h.section_id not in pinned]
    assert len(hits) > 3
    gated = hits[:3]
    transport = Recorder(reply(GOOD))
    run(build(transport, tmp_path), hits)
    sent = json.dumps(transport.calls[0]["payload"], ensure_ascii=False)
    user = json.loads(transport.calls[0]["payload"]["messages"][1]["content"])
    assert [s["id"] for s in user["sections"]] == [h.section_id for h in gated]
    assert user["question"] == QUESTION and user["jurisdiction"]["code"] == "CA-ON"
    for other in ("bc-esa-1996:", "ab-esc-2000:", "ca-clc-1985:"):
        assert other not in sent
    for h in hits[3:]:
        assert h.section_id not in sent


def test_the_prompt_file_is_the_system_message(on_hits, tmp_path):
    transport = Recorder(reply(GOOD))
    run(build(transport, tmp_path), on_hits)
    prompt = (ROOT / "src" / "jurisengine" / "service" / "prompts" / f"{PROMPT_VERSION}.txt").read_text(encoding="utf-8")
    assert transport.calls[0]["payload"]["messages"][0] == {"role": "system", "content": prompt}


# --- every rejection falls back to the extractive answer with its reason code ----------------

REJECTED = [
    ({"answer": GOOD["answer"], "cited": ["bc-esa-1996:s40(2)"]}, "cited_outside_set"),
    ({"answer": GOOD["answer"], "cited": []}, "cited_outside_set"),
    ({"answer": "Overtime starts after 40 hours in a work week.", "cited": ["on-esa-2000:s22(1)"]},
     "ungrounded_number"),
    ({"answer": "Unlike British Columbia, overtime starts after 44 hours.", "cited": ["on-esa-2000:s22(1)"]},
     "foreign_jurisdiction"),
    ({"answer": "Under the Canada Labour Code overtime starts after 44 hours.", "cited": ["on-esa-2000:s22(1)"]},
     "foreign_jurisdiction"),
    ({"answer": "Au Québec, les heures supplémentaires commencent après 44 heures.", "cited": ["on-esa-2000:s22(1)"]},
     "foreign_jurisdiction"),
    ({"answer": "Line one.\nESA 2000, s. 22(1): \"invented\"", "cited": ["on-esa-2000:s22(1)"]}, "bad_output"),
    ({"answer": "", "cited": ["on-esa-2000:s22(1)"]}, "bad_output"),
    ({"answer": "x" * 601, "cited": ["on-esa-2000:s22(1)"]}, "bad_output"),
    ({"text": GOOD["answer"]}, "bad_output"),
    ("not json at all", "bad_output"),
    ({"answer": GOOD["answer"], "cited": "on-esa-2000:s22(1)"}, "bad_output"),
]


@pytest.mark.parametrize("content,reason", REJECTED)
def test_rejected_output_falls_back_with_reason(content, reason, on_hits, tmp_path):
    draft = run(build(Recorder(reply(content)), tmp_path), on_hits)
    expected = extractive_answer(on_hits, "CA-ON", AS_OF, LOCALE)
    assert (draft.text, draft.cited_ids) == (expected.text, expected.cited_ids)
    assert draft.meta["answered_by"] == "extractive"
    assert draft.meta["fallback"] == reason


INVENTED = [  # #184 (2): a made-up quote inside the model's own sentence
    'ESA 2000, s. 22(1): "an employer shall pay overtime whenever it likes".',
    "The Act says “the employer decides when overtime is paid” for each work week.",
    'The Act says "overtime is optional" in each work week.',
]


@pytest.mark.parametrize("sentence", INVENTED)
def test_a_made_up_quote_in_the_sentence_is_rejected_as_content(sentence, on_hits, tmp_path):
    draft = run(build(Recorder(reply({"answer": sentence, "cited": GOOD["cited"]})), tmp_path), on_hits)
    assert draft.meta["answered_by"] == "extractive"
    assert draft.meta["fallback"] == "content"


@pytest.mark.parametrize("wrap", ['"{}"', "“{}”", '"{}."'])
def test_a_quote_taken_from_the_cited_section_is_kept(wrap, on_hits, tmp_path):
    span = "an employer shall pay an employee overtime pay"
    assert span in " ".join(next(h for h in on_hits if h.section_id == "on-esa-2000:s22(1)").text.split())
    sentence = "Under the Act, " + wrap.format(span) + " for hours past the weekly threshold."
    draft = run(build(Recorder(reply({"answer": sentence, "cited": GOOD["cited"]})), tmp_path), on_hits)
    assert draft.meta["answered_by"] == "llm_phrased"


def _text(ports, section_id):
    return ports.section_hit(section_id, AS_OF).text


def test_a_straight_apostrophe_matches_the_laws_typographic_one(ports):
    # verifier pass 1 on #191, E1: the corpus writes ’ and “ ”; a model writes ' and "
    from jurisengine.service.llm_check import invented_quotes
    law = _text(ports, "ab-esc-2000:s2.1")
    assert "employee’s employment is" in " ".join(law.split())
    assert invented_quotes('The Code says "employee\'s employment is" covered.', [law]) == []
    assert invented_quotes("The Code says “employee's employment is” covered.", [law]) == []


@pytest.mark.parametrize("sentence", [
    'The Act says "An employer shall pay an employee overtime pay" here.',      # capitalised start
    'The Code says "they are entitled to be paid for the overtime" here.',      # crosses a line break
    'The Act says "...an employer shall pay" here.',                            # leading dots
    'The Act says "an employer shall pay…" here.',                          # Unicode ellipsis
    'The Act says "an employer shall pay ..." here.',                           # trailing dots
    'The Act says "an employer shall pay.," here.',                             # dot before a comma (delta)
    'The Act says "an employer shall pay...," here.',                           # dots before a comma (delta)
])
def test_case_whitespace_and_ellipses_do_not_reject_a_true_quote(sentence, ports):
    # verifier pass 1 on #191, S1 and S2
    from jurisengine.service.llm_check import invented_quotes
    texts = [_text(ports, "on-esa-2000:s22(1)"), _text(ports, "ca-clc-1985:s174")]
    assert invented_quotes(sentence, texts) == []


def test_a_json_reply_in_a_code_fence_is_read(on_hits, tmp_path):
    fenced = "```json\n" + json.dumps(GOOD) + "\n```"
    draft = run(build(Recorder(reply(fenced)), tmp_path), on_hits)
    assert draft.meta["answered_by"] == "llm_phrased"


def test_resolved_jurisdiction_name_is_allowed(on_hits, tmp_path):
    content = {"answer": "In Ontario, overtime starts after 44 hours in a work week.", "cited": GOOD["cited"]}
    draft = run(build(Recorder(reply(content)), tmp_path), on_hits)
    assert draft.meta["answered_by"] == "llm_phrased"


@pytest.mark.parametrize("error,reason", [(ApiTimeout("timed out"), "timeout"),
                                          (ApiError("HTTP 502"), "api_error")])
def test_api_failures_fall_back(error, reason, on_hits, tmp_path):
    draft = run(build(Recorder(error), tmp_path), on_hits)
    assert draft.meta == {"answered_by": "extractive", "model": PINS["haiku"].model,
                          "prompt": PROMPT_VERSION, "fallback": reason}


def test_reply_without_choices_is_an_api_error(on_hits, tmp_path):
    draft = run(build(Recorder({"error": {"message": "no"}}), tmp_path), on_hits)
    assert draft.meta["fallback"] == "api_error"


def test_missing_key_falls_back_without_calling(on_hits, tmp_path):
    transport = Recorder(reply(GOOD))
    draft = run(build(transport, tmp_path, env={}), on_hits)
    assert draft.meta["fallback"] == "no_key" and transport.calls == []


def test_budget_at_cap_falls_back_without_calling(on_hits, tmp_path):
    transport = Recorder(reply(GOOD))
    budget = Budget(tmp_path / "costs.json", cap=1e-9)
    generate = make_llm_phrased(QUESTION, pin=PINS["haiku"], transport=transport, budget=budget,
                                env={"OPENROUTER_API_KEY": KEY})
    draft = run(generate, on_hits)
    assert draft.meta["fallback"] == "budget" and transport.calls == []


def test_each_call_is_charged_before_it_is_sent(on_hits, tmp_path):
    seen = []

    def transport(payload, headers, timeout):
        seen.append(json.loads((tmp_path / "costs.json").read_text())["total_usd"])
        return reply(GOOD)
    run(build(transport, tmp_path), on_hits)
    assert seen and seen[0] > 0


def test_actual_cost_from_usage_is_in_meta(on_hits, tmp_path):
    draft = run(build(Recorder(reply(GOOD)), tmp_path), on_hits)
    assert draft.meta["cost_usd"] == RECORDED["usage"]["cost"]


def test_no_hits_gives_an_empty_draft_without_calling(tmp_path):
    transport = Recorder(reply(GOOD))
    draft = run(build(transport, tmp_path), [])
    assert (draft.text, draft.cited_ids) == ("", []) and transport.calls == []


# --- the key is never shown ------------------------------------------------------------------

def test_key_is_in_no_trace_or_error(ports, tmp_path, capsys):
    for result in (reply(GOOD), ApiError(f"HTTP 401 for key {KEY}"), ApiTimeout("t")):
        generate = build(Recorder(result), tmp_path)
        outcome = answer(Request(QUESTION, None, None, "CA-ON", AS_OF), ports, LOCALE, generate)
        assert KEY not in json.dumps(outcome.trace, default=str) + outcome.text
    out = capsys.readouterr()
    assert KEY not in out.out + out.err


# --- through the pipeline: valid answers pass D3; rejected ones are served extractive --------

def test_pipeline_serves_a_valid_model_answer(ports, tmp_path):
    outcome = answer(Request(QUESTION, None, None, "CA-ON", AS_OF), ports, LOCALE,
                     build(Recorder(reply(GOOD)), tmp_path))
    assert outcome.status == "answer"
    assert GOOD["answer"] in outcome.text
    step = next(s for s in outcome.trace if s["step"] == "generate")
    assert step["generator"] == "llm_phrased" and step["answered_by"] == "llm_phrased"
    assert next(s for s in outcome.trace if s["step"] == "validate")["problems"] == []


def test_pipeline_never_refuses_because_the_model_failed(ports, tmp_path):
    bad = {"answer": "Overtime starts after 40 hours.", "cited": ["bc-esa-1996:s40(2)"]}
    request = Request(QUESTION, None, None, "CA-ON", AS_OF)
    served = answer(request, ports, LOCALE, build(Recorder(reply(bad)), tmp_path))
    plain = answer(request, ports, LOCALE)
    assert (served.status, served.text, served.citations) == (plain.status, plain.text, plain.citations)
    step = next(s for s in served.trace if s["step"] == "generate")
    assert step["answered_by"] == "extractive" and step["fallback"] == "cited_outside_set"


def test_extractive_trace_is_unchanged(ports):
    outcome = answer(Request(QUESTION, None, None, "CA-ON", AS_OF), ports, LOCALE)
    step = next(s for s in outcome.trace if s["step"] == "generate")
    assert set(step) == {"step", "generator", "cited"}


# --- the command line: a run with llm_phrased and no key is the extractive run, labelled ------

def test_cli_run_without_key_serves_extractive_with_reason(tmp_path, monkeypatch):
    from jurisengine.service import cli
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    questions = ROOT / "data" / "regression"
    common = ["run", "--fixtures", str(ROOT / "data" / "corpus"), "--seed", str(SEED),
              "--questions", str(questions), "--as-of", AS_OF.isoformat()]
    assert cli.main([*common, "--out", str(tmp_path / "plain.jsonl")]) == 0
    assert cli.main([*common, "--generator", "llm_phrased", "--out", str(tmp_path / "llm.jsonl")]) == 0
    plain = [json.loads(x) for x in (tmp_path / "plain.jsonl").read_text(encoding="utf-8").splitlines()]
    llm = [json.loads(x) for x in (tmp_path / "llm.jsonl").read_text(encoding="utf-8").splitlines()]
    assert [(p["response"]["status"], p["response"]["text"]) for p in plain] == \
           [(p["response"]["status"], p["response"]["text"]) for p in llm]
    steps = [s for line in llm for s in line["response"]["trace"] if s["step"] == "generate"]
    assert steps and all(s["answered_by"] == "extractive" and s["fallback"] == "no_key" for s in steps)


def test_env_cap_lowers_the_budget(on_hits, tmp_path):
    transport = Recorder(reply(GOOD))
    env = {"OPENROUTER_API_KEY": KEY, "JRAG_COSTS_PATH": str(tmp_path / "c.json"), "JRAG_COSTS_CAP": "1e-9"}
    draft = run(make_llm_phrased(QUESTION, pin=PINS["haiku"], transport=transport, env=env), on_hits)
    assert draft.meta["fallback"] == "budget" and transport.calls == []


@pytest.mark.parametrize("cap", ["eleven", "11"])
def test_env_cap_that_is_not_allowed_stops_the_call(cap, on_hits, tmp_path):
    transport = Recorder(reply(GOOD))
    env = {"OPENROUTER_API_KEY": KEY, "JRAG_COSTS_PATH": str(tmp_path / "c.json"), "JRAG_COSTS_CAP": cap}
    draft = run(make_llm_phrased(QUESTION, pin=PINS["haiku"], transport=transport, env=env), on_hits)
    assert draft.meta["fallback"] == "budget" and transport.calls == []


# --- citation choice stays with code (live run 14 Nov: a model citing a subset dropped the --------
# --- section a correct answer needs, so a probe flipped to answered wrongly; DECISIONS) ----------

def test_answer_cites_and_quotes_every_gated_section_whatever_the_model_relied_on(ports, on_hits, tmp_path):
    pinned = {h.section_id for h in on_hits}
    hits = on_hits + [h for h in ports.retrieve("overtime hours week", "CA-ON", AS_OF) if h.section_id not in pinned]
    gated = hits[:3]
    content = {"answer": "Overtime starts after 44 hours in a work week.", "cited": [gated[0].section_id]}
    draft = run(build(Recorder(reply(content)), tmp_path), hits)
    assert draft.meta["answered_by"] == "llm_phrased"
    assert draft.cited_ids == [h.section_id for h in gated]
    assert draft.meta["relied_on"] == [gated[0].section_id]
    for h in gated:
        assert LOCALE["answer.quote"].format(citation=h.citation, text=h.text) in draft.text.split("\n")
    assert draft.cited_ids == extractive_answer(hits, "CA-ON", AS_OF, LOCALE).cited_ids


def test_a_rejected_reply_keeps_its_cost(on_hits, tmp_path):
    bad = {"answer": "Overtime starts after 40 hours.", "cited": ["on-esa-2000:s22(1)"]}
    draft = run(build(Recorder(reply(bad)), tmp_path), on_hits)
    assert draft.meta["fallback"] == "ungrounded_number"
    assert draft.meta["cost_usd"] == RECORDED["usage"]["cost"]


def test_default_pin_is_the_chosen_model():  # DECISIONS 14 Nov 2026
    import inspect
    from jurisengine.service import cli
    from jurisengine.service.generators import generator_for
    assert inspect.signature(make_llm_phrased).parameters["pin"].default == PINS["flash-lite"]
    assert inspect.signature(generator_for).parameters["model"].default == "flash-lite"
    run_parser = cli._parser()._subparsers._group_actions[0].choices["run"]
    assert run_parser.get_default("model") == "flash-lite"


# --- verifier pass 1 on #138 ---------------------------------------------------------------

import http.client  # noqa: E402
import socket  # noqa: E402
import urllib.error  # noqa: E402

from jurisengine.service import llm_client  # noqa: E402
from jurisengine.sim.budget import BudgetLockLeft  # noqa: E402


@pytest.mark.parametrize("error", [ConnectionResetError("reset"), http.client.IncompleteRead(b"x"),
                                   RuntimeError("anything else")])
def test_any_transport_exception_falls_back(error, on_hits, tmp_path):
    draft = run(build(Recorder(error), tmp_path), on_hits)
    assert draft.meta["answered_by"] == "extractive" and draft.meta["fallback"] == "api_error"


def test_a_number_from_the_computed_values_is_accepted(on_hits, tmp_path):
    content = {"answer": "You are owed 2 hours of overtime; overtime starts after 44 hours.",
               "cited": ["on-esa-2000:s22(1)"]}
    generate = make_llm_phrased(QUESTION, pin=PINS["haiku"], transport=Recorder(reply(content)),
                                budget=Budget(tmp_path / "c.json", cap=5.0),
                                env={"OPENROUTER_API_KEY": KEY}, computed={"owed_hours": "2"})
    draft = run(generate, on_hits)
    assert draft.meta["answered_by"] == "llm_phrased", draft.meta


def test_a_budget_lock_left_behind_falls_back(on_hits, tmp_path):
    class Stuck:
        def charge(self, estimate, label):
            raise BudgetLockLeft("lock left")
    transport = Recorder(reply(GOOD))
    generate = make_llm_phrased(QUESTION, pin=PINS["haiku"], transport=transport, budget=Stuck(),
                                env={"OPENROUTER_API_KEY": KEY})
    assert run(generate, on_hits).meta["fallback"] == "budget" and transport.calls == []


def test_without_costs_path_an_unwritable_checkout_uses_the_temp_dir(monkeypatch, tmp_path):
    from jurisengine.service import llm_phrased
    monkeypatch.setattr(llm_phrased, "_writable", lambda path: False)
    monkeypatch.setattr(llm_phrased.tempfile, "gettempdir", lambda: str(tmp_path))
    budget = llm_phrased._default_budget({})
    budget.charge(0.001, "t")
    assert (tmp_path / "jrag_costs.json").exists()


@pytest.mark.parametrize("sentence", ["Unlike California law, overtime starts after 44 hours.",
                                      "Under the Fair Labor Standards Act overtime starts after 44 hours."])
def test_a_foreign_law_outside_canada_is_rejected(sentence, on_hits, tmp_path):
    draft = run(build(Recorder(reply({"answer": sentence, "cited": GOOD["cited"]})), tmp_path), on_hits)
    assert draft.meta["fallback"] == "foreign_jurisdiction"


def test_a_sentence_naming_the_jurisdiction_by_code_falls_back(on_hits, tmp_path):
    # DESIGN 5.34 (delta check on #210): through the generator, not only sentence_problem
    sentence = "Under CA-ON law, overtime starts after 44 hours."
    draft = run(build(Recorder(reply({"answer": sentence, "cited": GOOD["cited"]})), tmp_path), on_hits)
    assert draft.meta["fallback"] == "jurisdiction_code"


def _urlopen_raising(error):
    def urlopen(request, timeout):
        raise error
    return urlopen


@pytest.mark.parametrize("error,kind", [
    (urllib.error.HTTPError(llm_client.URL, 401, f"bad key {KEY}", {}, None), llm_client.ApiError),
    (urllib.error.URLError(socket.timeout("t")), llm_client.ApiTimeout),
    (urllib.error.URLError(f"refused {KEY}"), llm_client.ApiError),
    (TimeoutError("t"), llm_client.ApiTimeout),
    (ConnectionResetError(f"reset {KEY}"), llm_client.ApiError),
    (http.client.RemoteDisconnected("gone"), llm_client.ApiError),
])
def test_http_transport_maps_failures_without_the_key(error, kind, monkeypatch):
    monkeypatch.setattr(llm_client.urllib.request, "urlopen", _urlopen_raising(error))
    with pytest.raises(llm_client.ApiError) as raised:
        llm_client.http_transport({"a": 1}, llm_client.headers(KEY), 1)
    assert type(raised.value) is kind
    assert KEY not in str(raised.value)
    assert raised.value.__cause__ is None or KEY not in repr(raised.value.__cause__)


def test_http_transport_unreadable_body_is_an_api_error(monkeypatch):
    class Body:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def read(self):
            return b"not json"
    monkeypatch.setattr(llm_client.urllib.request, "urlopen", lambda request, timeout: Body())
    with pytest.raises(llm_client.ApiError):
        llm_client.http_transport({}, llm_client.headers(KEY), 1)


# --- verifier pass 2 on #138 -----------------------------------------------------------------

import math  # noqa: E402


@pytest.mark.parametrize("usage", ["x", [1], 3, {"cost": float("nan")}, {"cost": float("inf")}])
def test_a_malformed_usage_never_breaks_the_answer(usage, on_hits, tmp_path):
    body = reply(GOOD)
    body["usage"] = usage
    draft = run(build(Recorder(body), tmp_path), on_hits)
    assert draft.meta["answered_by"] == "llm_phrased"
    assert "cost_usd" not in draft.meta or math.isfinite(draft.meta["cost_usd"])


def test_deeply_nested_reply_is_bad_output(on_hits, tmp_path):
    draft = run(build(Recorder(reply("[" * 3000 + "]" * 3000)), tmp_path), on_hits)
    assert draft.meta["fallback"] == "bad_output"


@pytest.mark.parametrize("sentence", ["You are owed two hours of overtime.",
                                      "After six and a half years you get more vacation.",
                                      "Overtime starts after forty-four hours."])
def test_a_number_in_words_not_in_the_sections_is_rejected(sentence, on_hits, tmp_path):
    draft = run(build(Recorder(reply({"answer": sentence, "cited": GOOD["cited"]})), tmp_path), on_hits)
    assert draft.meta["fallback"] == "ungrounded_number"


def test_a_number_in_words_that_the_section_writes_is_accepted(on_hits, tmp_path):
    content = {"answer": "Overtime is paid at one and one-half times the regular rate after 44 hours.",
               "cited": GOOD["cited"]}
    assert run(build(Recorder(reply(content)), tmp_path), on_hits).meta["answered_by"] == "llm_phrased"


def test_default_cap_for_the_model_generator_is_five(tmp_path):
    from jurisengine.service import llm_phrased
    budget = llm_phrased._default_budget({"JRAG_COSTS_PATH": str(tmp_path / "c.json")})
    from jurisengine.sim.budget import BudgetExceeded
    with pytest.raises(BudgetExceeded):
        budget.charge(5.01, "over")
    budget.charge(5.0, "at cap")


def test_no_caller_passes_computed_values_until_the_gate_takes_them():
    # DESIGN 5.23: the pipeline's D3 gate passes no computed values, so a caller that passed
    # them to the generator alone would turn valid model answers into CITATION_INVALID refusals.
    src = ROOT / "src" / "jurisengine"
    callers = [p for p in src.rglob("*.py") if "computed=" in p.read_text(encoding="utf-8")
               and p.name != "llm_phrased.py"]
    assert callers == []


def test_a_number_word_whose_digits_the_section_or_computed_values_hold_is_accepted(on_hits, tmp_path):
    content = {"answer": "You are owed two hours; overtime starts after 44 hours.", "cited": GOOD["cited"]}
    generate = make_llm_phrased(QUESTION, pin=PINS["haiku"], transport=Recorder(reply(content)),
                                budget=Budget(tmp_path / "c.json", cap=5.0),
                                env={"OPENROUTER_API_KEY": KEY}, computed={"owed_hours": "2"})
    assert run(generate, on_hits).meta["answered_by"] == "llm_phrased"


# --- delta check on #138 ---------------------------------------------------------------------

@pytest.mark.parametrize("usage", [{"cost": 10 ** 400}, {"cost": -1.0}])
def test_an_impossible_cost_is_dropped_and_never_breaks_the_answer(usage, on_hits, tmp_path):
    body = reply(GOOD)
    body["usage"] = usage
    draft = run(build(Recorder(body), tmp_path), on_hits)
    assert draft.meta["answered_by"] == "llm_phrased" and "cost_usd" not in draft.meta


def test_a_number_word_with_no_digits_is_checked_alone(on_hits, tmp_path):
    content = {"answer": "Overtime is paid at twice the regular rate after 44 hours.", "cited": GOOD["cited"]}
    assert run(build(Recorder(reply(content)), tmp_path), on_hits).meta["fallback"] == "ungrounded_number"


@pytest.mark.parametrize("sentence", ["The employer must pay the man.", "Les employés ont.",
                                      "Turn the machine ON before the shift.", "Ask the employer."])
def test_ordinary_words_are_not_jurisdiction_names(sentence):
    from jurisengine.service.jurisdiction_names import foreign_names
    assert foreign_names(sentence, "CA-BC") == []


@pytest.mark.parametrize("sentence,name", [("In QC the rule differs.", "QC"), ("AB has its own rule.", "AB")])
def test_capital_abbreviations_are_names(sentence, name):
    from jurisengine.service.jurisdiction_names import foreign_names
    assert foreign_names(sentence, "CA-BC") == [name]
