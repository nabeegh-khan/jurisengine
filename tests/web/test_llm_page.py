"""DESIGN 5.23: the page uses llm_phrased only when the key is in the function's environment,
and every answer says which generator answered. No network: the transport is replaced."""
import json
from pathlib import Path

from fastapi.testclient import TestClient

from jurisengine.service import llm_client
from jurisengine.web.app import create_app

ROOT = Path(__file__).resolve().parents[2]
QUESTION = "How much overtime is this employee owed this week?"
RECORDED = json.loads((ROOT / "tests" / "fixtures" / "openrouter_reply.json").read_text(encoding="utf-8"))
GOOD = {"answer": "Overtime starts after 44 hours in a work week.", "cited": ["on-esa-2000:s22(1)"]}


def client():
    return TestClient(create_app(adapter="memory", fixtures=ROOT / "data" / "corpus",
                                 seed=ROOT / "data" / "seed",
                                 records=ROOT / "data" / "demo" / "employees.json"))


def ask(c):
    return c.post("/api/answer", json={"question": QUESTION, "record_id": "on-worker"}).json()


def test_without_key_the_page_answers_extractive(monkeypatch):
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    calls = []
    monkeypatch.setattr(llm_client, "http_transport", lambda *a: calls.append(a))
    body = ask(client())
    assert body["status"] == "answer" and body["generator"] == "extractive"
    assert calls == []
    step = next(s for s in body["trace"] if s["step"] == "generate")
    assert set(step) == {"step", "generator", "cited"}  # no model was asked


def test_with_key_the_page_answers_llm_phrased(monkeypatch, tmp_path):
    monkeypatch.setenv("OPENROUTER_API_KEY", "sk-or-v1-PAGE-TEST")
    monkeypatch.setenv("JRAG_COSTS_PATH", str(tmp_path / "costs.json"))
    reply = json.loads(json.dumps(RECORDED))
    reply["choices"][0]["message"]["content"] = json.dumps(GOOD)
    monkeypatch.setattr(llm_client, "http_transport", lambda payload, headers, timeout: reply)
    body = ask(client())
    assert body["status"] == "answer" and body["generator"] == "llm_phrased"
    assert GOOD["answer"] in body["text"]
    assert body["amount"]["owed"] == 2  # the arithmetic is code's, whatever generator answered
    assert "sk-or-v1-PAGE-TEST" not in json.dumps(body)


def test_with_key_a_failing_model_still_answers(monkeypatch, tmp_path):
    monkeypatch.setenv("OPENROUTER_API_KEY", "sk-or-v1-PAGE-TEST")
    monkeypatch.setenv("JRAG_COSTS_PATH", str(tmp_path / "costs.json"))

    def down(payload, headers, timeout):
        raise llm_client.ApiError("HTTP 503")
    monkeypatch.setattr(llm_client, "http_transport", down)
    body = ask(client())
    assert body["status"] == "answer" and body["generator"] == "extractive"
    step = next(s for s in body["trace"] if s["step"] == "generate")
    assert step["fallback"] == "api_error"


def test_page_shows_which_generator_answered():
    page = (ROOT / "src" / "jurisengine" / "web" / "page.html").read_text(encoding="utf-8")
    assert "answered by " in page and "body.generator" in page
