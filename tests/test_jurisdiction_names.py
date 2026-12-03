"""DESIGN 5.34: the reader sees a jurisdiction's name, never its code (answer intro, foreign-law notice,
card chip); codes stay in identifiers. The error log's notice check: tests/test_error_log.py."""
import json
import re
from datetime import date
from pathlib import Path

import pytest

from jurisengine import reference


def name_of(code):
    return reference.display_name(code)


ROOT = Path(__file__).resolve().parents[1]
AS_OF = date(2026, 11, 12)
CODE = re.compile(r"(?<![\w-])CA(?:-[A-Z]{2})?(?![\w-])")


@pytest.mark.parametrize("code, name", [("CA-ON", "Ontario"), ("CA-BC", "British Columbia"), ("CA-AB", "Alberta"),
                                        ("CA", "Canada (federal)"), ("CA-YT", "Yukon"), ("CA-NB", "New Brunswick")])
def test_name_of_gives_the_jurisdiction_s_name(code, name):
    assert name_of(code) == name


def test_name_of_returns_an_unknown_code_unchanged():
    assert name_of("CA-XX") == "CA-XX" and name_of(None) is None


def _served(questions_dir: Path | None, tmp_path: Path) -> list[dict]:
    from jurisengine.service.cli import main as cli
    out = tmp_path / "run.jsonl"
    args = ["run", "--fixtures", str(ROOT / "data" / "corpus"), "--seed", str(ROOT / "data" / "seed"),
            "--as-of", AS_OF.isoformat(), "--out", str(out)]
    assert cli(args + (["--questions", str(questions_dir)] if questions_dir else [])) == 0
    return [json.loads(line)["response"] for line in out.read_text(encoding="utf-8").splitlines()]


@pytest.mark.parametrize("questions", [None, "data/probes", "data/public"])
def test_no_answer_or_caveat_in_the_three_sets_shows_a_jurisdiction_code(questions, tmp_path):
    responses = _served(ROOT / questions if questions else None, tmp_path)
    answers = [r for r in responses if r["status"] == "answer"]
    assert answers
    shown = [(r["text"], c) for r in answers for c in [r["text"], *r.get("caveats", [])] if CODE.search(c)]
    assert shown == []
    # the intro is a line of its own; an absent-rule answer (5.24) opens with its named line first
    assert all(any(line.startswith(f"Under the law of {name_of(r['jurisdiction'])} in force on")
                   for line in r["text"].splitlines()) for r in answers)


def test_the_foreign_law_notice_names_the_jurisdiction():
    from jurisengine.service.adapters import open_ports
    from jurisengine.service.generators import generator_named
    from jurisengine.service.locale import load_locale
    from jurisengine.service.pipeline import Request, answer
    with open_ports("memory", ROOT / "data" / "corpus", ROOT / "data" / "seed", "en") as ports:
        outcome = answer(Request("Under the wage law of Illinois, am I owed overtime after 44 hours in a week?",
                                 None, None, "CA-BC", AS_OF), ports, load_locale("en"), generator_named("extractive"))
    notices = [c for c in outcome.caveats if "outside Canada" in c]
    assert notices and "applies British Columbia law only" in notices[0] and not CODE.search(notices[0])


def test_the_answer_api_returns_the_name_beside_the_code_and_the_chip_shows_the_name(monkeypatch):
    from fastapi.testclient import TestClient

    from jurisengine.web.app import create_app
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    client = TestClient(create_app(adapter="memory", fixtures=ROOT / "data" / "corpus", seed=ROOT / "data" / "seed",
                                   records=ROOT / "data" / "demo" / "employees.json"))
    body = client.post("/api/answer", json={"question": "How much overtime is this employee owed this week?",
                                            "record_id": "on-worker"}).json()
    assert (body["jurisdiction"], body["jurisdiction_name"]) == ("CA-ON", "Ontario")
    page = (ROOT / "src" / "jurisengine" / "web" / "page.html").read_text(encoding="utf-8")
    assert "body.jurisdiction_name" in page and 'el("span", body.jurisdiction ||' not in page


def _lead(name: str):
    from jurisengine.harness.claims import split_claims
    text = f"Under the law of {name} in force on 2026-11-12, the relevant provisions are:\nNot advice."
    return split_claims({"status": "answer", "text": text, "citations": []})


@pytest.mark.parametrize("code, written", [("CA-ON", "Ontario"), ("CA-BC", "British Columbia"),
                                           ("CA", "Canada (federal)"), ("CA-NB", "New Brunswick"),
                                           ("CA-BC", "CA-BC")])  # a dated run's lead keeps its code
def test_the_6_4_lead_line_is_read_as_written_and_not_contradicted(code, written):
    # verifier pass 1 on #210: the splitter took \S+ and compared it with the code
    from jurisengine.harness.context import Context, Result
    from jurisengine.harness.hallucination import contradiction
    claims = _lead(written)
    assert [(c.kind, c.jurisdiction) for c in claims] == [("lead", written)]
    result = Result({"id": "q", "jurisdiction": code}, {"status": "answer"}, AS_OF)
    assert contradiction(Context(), result, claims[0], AS_OF) is None


def test_a_lead_line_naming_another_jurisdiction_is_still_contradicted():
    from jurisengine.harness.context import Context, Result
    from jurisengine.harness.hallucination import contradiction
    result = Result({"id": "q", "jurisdiction": "CA-BC"}, {"status": "answer"}, AS_OF)
    assert contradiction(Context(), result, _lead("Ontario")[0], AS_OF) == "lead_jurisdiction"


@pytest.mark.parametrize("sentence", ["This answer applies CA-ON law.", "Under CA law overtime starts after 40 hours."])
def test_a_model_sentence_with_a_jurisdiction_code_fails_its_checks(sentence):
    from jurisengine.service.llm_check import sentence_problem
    assert sentence_problem(sentence, [], ["after 40 hours"], "CA-ON", []) == "jurisdiction_code"


def test_a_draft_rejected_for_a_code_gets_the_validator_block_on_the_card():
    from jurisengine.web.blocked import REJECTIONS
    text = json.loads((ROOT / "locales" / "en.json").read_text(encoding="utf-8")).get("blocked.jurisdiction_code", "")
    assert "jurisdiction_code" in REJECTIONS and text.startswith("Blocked:") and "{" not in text
    assert not re.search(r"\d", text)  # answer and block templates hold no digit (check_locales)
