"""DESIGN 5.10 (Nabeegh's rule, 14 Nov 2026 17:44): every refusal the page shows leads with a
plain, polite sentence that says what cannot be answered and why; the reason code follows in small
type under it, never as the headline."""
import json
import re
from pathlib import Path

import pytest

from test_demo_page import ask, make_client

ROOT = Path(__file__).resolve().parents[2]
LOCALE = json.loads((ROOT / "locales" / "en.json").read_text(encoding="utf-8"))
PAGE = (ROOT / "src" / "jurisengine" / "web" / "page.html").read_text(encoding="utf-8")
# reason.<CODE>, and every text the pipeline puts in its place: the exemption texts
# (NOT_APPLICABLE, pipeline.py) and the concept-scope text (NOT_COVERED), plus three NO_SUPPORT texts
REFUSAL_KEYS = sorted([k for k in LOCALE if k.startswith(("reason.", "exemption.", "not_covered."))]
                      + ["foreign_law", "several_topics", "absent_section"])
CODE = re.compile(r"\b[A-Z]{2,}(?:_[A-Z]+)+\b")


def first_sentence(text: str) -> str:
    return re.split(r"(?<=[.?!])\s", text, maxsplit=1)[0]


def test_the_refusal_keys_include_every_reason_code():
    assert {"reason.NO_SUPPORT", "reason.NOT_COVERED", "reason.NOT_APPLICABLE",
            "reason.JURISDICTION_UNRESOLVED", "exemption.overtime_weekly.CA-ON",
            "not_covered.concept"} <= set(REFUSAL_KEYS)


@pytest.mark.parametrize("key", REFUSAL_KEYS)
def test_each_refusal_text_opens_with_a_polite_sentence_saying_what_and_why(key):
    lead = first_sentence(LOCALE[key])
    assert lead.startswith("Sorry, I can't answer"), lead
    assert " because " in lead, lead


@pytest.mark.parametrize("key", REFUSAL_KEYS)
def test_no_refusal_text_names_a_reason_code(key):
    assert not CODE.search(LOCALE[key]), LOCALE[key]


def _refusal_branch() -> str:
    render = PAGE[PAGE.index("function render(body)"):]
    return render[render.index("} else {"):render.index("const chips")]


def test_the_refusal_card_shows_the_sentence_before_the_code():
    branch = _refusal_branch()
    assert branch.index("body.text") < branch.index("body.reason_code"), branch


def test_the_reason_code_is_small_never_the_headline():
    branch = _refusal_branch()
    assert branch.count("body.reason_code") == 1, branch
    code_line = next(line for line in branch.splitlines() if "body.reason_code" in line)
    assert '"code"' in code_line and '"big"' not in code_line, code_line
    assert re.search(r"\.code\s*\{[^}]*font-size:\s*\.8rem", PAGE)
    lead_size = float(re.search(r"\.lead\s*\{[^}]*font-size:\s*([\d.]+)rem", PAGE).group(1))
    assert lead_size > 0.8
    lead_line = next(line for line in branch.splitlines() if "body.text" in line)
    assert '"lead"' in lead_line, lead_line


def test_the_page_api_returns_the_polite_text_for_a_refusal():
    code = "NOT_COVERED"
    body = ask(make_client(), record_id="quebec-worker").json()
    assert body["reason_code"] == code
    assert body["text"].startswith("Sorry, I can't answer") and code not in body["text"]


def test_a_question_no_topic_covers_is_refused_politely():
    body = make_client().post("/api/answer", json={
        "question": "Can my employer fire me for criticising the company on my personal Instagram?",
        "record_id": "on-worker"}).json()
    assert body["reason_code"] == "NO_SUPPORT"
    assert body["text"].startswith("Sorry, I can't answer")


@pytest.mark.parametrize("body, code", [
    ({"record_id": "on-supervisor"}, "NOT_APPLICABLE"),
    ({"record_id": "on-worker",
      "question": "Does my employer have to give me WHMIS training on hazardous products?"}, "NOT_COVERED"),
])
def test_the_texts_that_replace_the_reason_are_polite_too(body, code):
    answer = ask(make_client(), **body).json()
    assert answer["reason_code"] == code, answer
    assert answer["text"].startswith("Sorry, I can't answer"), answer["text"]


def test_the_refusal_branch_only_appends_so_the_code_cannot_move_above_the_sentence():
    branch = _refusal_branch()
    assert "prepend" not in branch and "insertBefore" not in branch and "before(" not in branch, branch
    assert "card.append(" in branch


def test_no_rule_after_code_makes_it_larger():
    sizes = re.findall(r"\.code\b[^{]*\{[^}]*font-size:\s*([\d.]+)rem", PAGE)
    assert sizes == [".8"], sizes


def test_a_request_error_says_retry_only_for_a_server_error():
    start = PAGE.index("if (!res.ok)")
    block = PAGE[start:PAGE.index("return;", start)]
    server = block[block.index("res.status >= 500"):]
    when_5xx = server[server.index("?"):server.index(":")]
    when_4xx = server[server.index(":"):server.index(";")]
    assert "try again" in when_5xx and "Please check" not in when_5xx, when_5xx
    assert "Please check the question and the location" in when_4xx and "try again" not in when_4xx, when_4xx


def test_the_location_input_has_the_servers_length_limit():
    line = next(line for line in PAGE.splitlines() if 'id="location"' in line)
    from jurisengine.web.app import FIELD_MAX
    assert f'maxlength="{FIELD_MAX}"' in line, line


def test_a_request_error_leads_with_a_plain_polite_line():
    start = PAGE.index("if (!res.ok)")
    block = PAGE[start:PAGE.index("return;", start)]
    assert "Sorry," in block and '"lead"' in block and "JSON.stringify" not in block, block
    assert block.index('"lead"') < block.index('"HTTP "'), block
