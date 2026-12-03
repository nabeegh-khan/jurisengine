"""DESIGN 5.25: the response's `card` is built in code from the pipeline's outcome; the model
supplies only the summary sentences, and only when its reply passed 5.23's checks."""
import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from jurisengine.service import llm_client
from jurisengine.web.app import create_app
from jurisengine.web.card import refusal_card

ROOT = Path(__file__).resolve().parents[2]
QUESTION = "How much overtime is this employee owed this week?"
RECORDED = json.loads((ROOT / "tests" / "fixtures" / "openrouter_reply.json").read_text(encoding="utf-8"))
LOCALE = json.loads((ROOT / "locales" / "en.json").read_text(encoding="utf-8"))
PAGE = (ROOT / "src" / "jurisengine" / "web" / "page.html").read_text(encoding="utf-8")
TEMPLATE = "The law of Ontario in force on {as_of} deals with overtime counted by the week in the sections cited below."


def client():
    return TestClient(create_app(adapter="memory", fixtures=ROOT / "data" / "corpus",
                                 seed=ROOT / "data" / "seed",
                                 records=ROOT / "data" / "demo" / "employees.json"))


def ask(c, **body):
    return c.post("/api/answer", json={"question": QUESTION, **body}).json()


def with_model(monkeypatch, tmp_path, content):
    monkeypatch.setenv("OPENROUTER_API_KEY", "sk-or-v1-CARD-TEST")
    monkeypatch.setenv("JRAG_COSTS_PATH", str(tmp_path / "costs.json"))
    reply = json.loads(json.dumps(RECORDED))
    reply["choices"][0]["message"]["content"] = content
    monkeypatch.setattr(llm_client, "http_transport", lambda payload, headers, timeout: reply)


def test_extractive_answer_card_has_the_template_summary_and_one_snippet_per_citation(monkeypatch):
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    body = ask(client(), record_id="on-worker")
    card = body["card"]
    assert card["summary"] == TEMPLATE.format(as_of=body["as_of"]) and card["summary_source"] == "template"
    assert [c["citation"] for c in card["citations"]] == [c["citation"] for c in body["citations"]]
    for line in card["citations"]:
        assert line["jurisdiction_name"] == "Ontario" and line["bold"]
        assert len(line["before"] + line["bold"] + line["after"]) <= 200
    s22 = next(c for c in card["citations"] if c["section_id"] == "on-esa-2000:s22(1)")
    assert s22["bold"] == "in excess of 44 hours in each work week"


@pytest.mark.parametrize("record", ["on-worker", "bc-worker", "federal-worker", "alberta-worker"])
def test_every_snippet_is_an_exact_substring_of_the_cited_provision(monkeypatch, record):
    # pass 2 on #170: the source is the cited provision with its in-force descendants (5.10)
    from datetime import date
    from jurisengine.service.adapters import open_ports
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    body = ask(client(), record_id=record)
    with open_ports("memory", ROOT / "data" / "corpus", ROOT / "data" / "seed", "en") as ports:
        for line in body["card"]["citations"]:
            text = ports.provision_text(line["section_id"], date.fromisoformat(body["as_of"]))
            assert line["bold"] and line["before"] + line["bold"] + line["after"] in text


def test_a_model_summary_is_its_validated_sentences_cut_to_two(monkeypatch, tmp_path):
    sentences = ("Overtime starts after 44 hours in a work week. Under s. 22(1) it is paid as overtime pay. "
                 "This is the third sentence.")
    with_model(monkeypatch, tmp_path, json.dumps({"answer": sentences, "cited": ["on-esa-2000:s22(1)"]}))
    body = ask(client(), record_id="on-worker")
    assert body["generator"] == "llm_phrased", body["trace"]
    assert body["card"]["summary"] == ("Overtime starts after 44 hours in a work week. "
                                       "Under s. 22(1) it is paid as overtime pay.")
    assert body["card"]["summary_source"] == "model"
    step = next(s for s in body["trace"] if s["step"] == "generate")
    assert step["summary"] == sentences  # 5.25 guard: the one key the llm generate step gains


@pytest.mark.parametrize("reason", ["no_key", "timeout", "budget", "bad_output"])
def test_every_fallback_gives_the_template_summary(monkeypatch, tmp_path, reason):
    if reason == "no_key":
        monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
        body = ask(client(), record_id="on-worker")
    else:
        with_model(monkeypatch, tmp_path, "not json")
        if reason == "timeout":
            def slow(payload, headers, timeout):
                raise llm_client.ApiTimeout("slow")
            monkeypatch.setattr(llm_client, "http_transport", slow)
        if reason == "budget":
            monkeypatch.setenv("JRAG_COSTS_CAP", "not a number")
        body = ask(client(), record_id="on-worker")
        step = next(s for s in body["trace"] if s["step"] == "generate")
        assert step.get("fallback") == reason
    assert body["card"]["summary"] == TEMPLATE.format(as_of=body["as_of"])
    assert body["card"]["summary_source"] == "template"


def test_card_fields_other_than_the_summary_do_not_depend_on_the_model(monkeypatch, tmp_path):
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    plain = ask(client(), record_id="on-worker")["card"]
    with_model(monkeypatch, tmp_path, json.dumps({"answer": "Overtime starts after 44 hours in a work week.",
                                                  "cited": ["on-esa-2000:s22(1)"]}))
    model = ask(client(), record_id="on-worker")["card"]
    drop = lambda c: {k: v for k, v in c.items() if k not in ("summary", "summary_source")}
    assert drop(plain) == drop(model)


@pytest.mark.parametrize("code", sorted(k.split(".", 1)[1] for k in LOCALE if k.startswith("reason.")))
def test_a_refusal_card_is_the_served_text_and_its_code_only(code):
    text = LOCALE[f"reason.{code}"]
    assert refusal_card(text, code) == {"lead": text, "code": code}


def test_a_silent_statute_refusal_card_leads_with_the_silent_line(monkeypatch):
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    body = client().post("/api/answer", json={"question": "Is the non-compete clause in my contract enforceable?",
                                              "location": "British Columbia"}).json()
    assert body["status"] == "refusal" and body["reason_code"] == "NOT_APPLICABLE"
    assert body["card"] == {"lead": body["text"], "code": "NOT_APPLICABLE"}
    assert body["text"] == LOCALE["silent.non_compete.CA-BC"]


def test_the_page_renders_the_card_and_not_the_full_texts():
    render = PAGE[PAGE.index("function render"):PAGE.index("async function showTrace")]
    assert "body.card" in render and "card.citations" in render
    assert "threshold_text" not in render          # 5.10's threshold block quote left the card
    assert "el(\"p\", body.text)" not in render      # the full answer text is not on the card
    assert "showTrace" in render                   # the full text stays one click away
    assert "innerHTML" not in PAGE                 # every card string is written as text


def test_guard_no_hover_or_collapsed_citation_element():
    assert "<details" not in PAGE and "title=" not in PAGE and ":hover" not in PAGE


# Blind pass 2 on #170 (15 Nov): the snippet comes from the cited provision's own text, never "".

def test_a_term_path_answer_has_a_bold_snippet_on_every_line(monkeypatch):
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    body = client().post("/api/answer", json={"question": "Combien d'heures supplémentaires?",
                                              "location": "Canada (federal)"}).json()
    assert body["status"] == "answer", body.get("reason_code")
    assert all(line["bold"] for line in body["card"]["citations"])


def test_the_federal_card_shows_the_forty_hour_threshold(monkeypatch):
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    body = ask(client(), record_id="federal-worker")
    s169 = next(c for c in body["card"]["citations"] if c["section_id"] == "ca-clc-1985:s169(1)")
    assert s169["bold"] == "forty hours in a week"  # pass 3: equality, not containment


def test_the_bc_card_does_not_bold_a_cross_reference(monkeypatch):
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    body = ask(client(), record_id="bc-worker")
    for line in body["card"]["citations"]:
        assert not line["bold"].lower().startswith(("accordance with section", "section"))



def test_a_section_explanation_card_has_the_no_topic_summary_and_a_snippet_from_that_section(monkeypatch):
    # DESIGN 5.29 with 5.25 (pass 1 on #174)
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    body = client().post("/api/answer", json={"question": "What does s. 67.2 say?", "record_id": "on-worker"}).json()
    assert body["status"] == "answer"
    assert body["card"]["summary"] == LOCALE["summary.template_no_topic"].format(
        jurisdiction_name="Ontario", as_of=body["as_of"])
    [line] = body["card"]["citations"]
    assert line["section_id"] == "on-esa-2000:s67.2" and line["bold"]


@pytest.mark.parametrize("question", ["What does section 67.2 of the ESA say?", "What does section 67.2 say?"])
def test_an_explanation_bolds_the_prohibition_whatever_the_wording(monkeypatch, question):
    # #175 (6) end to end, now that 5.29 is on main: neither the Act's name nor "section" steers the bold
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    body = client().post("/api/answer", json={"question": question, "record_id": "on-worker"}).json()
    assert [c["section_id"] for c in body["citations"]] == ["on-esa-2000:s67.2"]
    assert body["card"]["citations"][0]["bold"].startswith("No employer shall")
