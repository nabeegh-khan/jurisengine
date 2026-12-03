"""DESIGN 5.31: the validator's block, shown on the card. The draft is prepared and labelled so;
the pipeline and the validator that block it are the real ones."""
import json
from datetime import date
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from jurisengine.service import llm_client
from jurisengine.service.memory_ports import MemoryPorts
from jurisengine.web.app import create_app

ROOT = Path(__file__).resolve().parents[2]
LOCALE = json.loads((ROOT / "locales" / "en.json").read_text(encoding="utf-8"))
PREPARED = json.loads((ROOT / "data" / "demo" / "prepared.json").read_text(encoding="utf-8"))
PAGE = (ROOT / "src" / "jurisengine" / "web" / "page.html").read_text(encoding="utf-8")
RECORDED = json.loads((ROOT / "tests" / "fixtures" / "openrouter_reply.json").read_text(encoding="utf-8"))
DRAFT = ROOT / "data" / "demo" / "recorded" / "wrong_province_draft.json"
WRONG = "bc-esa-1996:s40"
QUESTION = "How much overtime is this employee owed this week?"


@pytest.fixture(scope="module")
def client():
    return TestClient(create_app(adapter="memory", fixtures=ROOT / "data" / "corpus",
                                 seed=ROOT / "data" / "seed", records=ROOT / "data" / "demo" / "employees.json"))


@pytest.fixture(autouse=True)
def no_key(monkeypatch, tmp_path):
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    monkeypatch.setenv("JRAG_COSTS_PATH", str(tmp_path / "costs.json"))


def ports():
    return MemoryPorts.from_files(sorted((ROOT / "data" / "corpus").glob("*.txt")), ROOT / "data" / "seed", "en")


def generate_step(body):
    return next(s for s in body["trace"] if s["step"] == "generate")


def test_the_prepared_draft_is_the_recorded_envelope_citing_a_british_columbia_section():
    reply = json.loads(DRAFT.read_text(encoding="utf-8"))
    assert {k for k in reply if k != "choices"} >= {"id", "model", "usage"}
    assert reply["usage"]["cost"] == 0  # no model was called for it
    content = json.loads(reply["choices"][0]["message"]["content"])
    assert WRONG in content["cited"]
    assert ports().lookup(WRONG).jurisdiction == "CA-BC"


def test_the_validator_check_blocks_the_wrong_province_citation(client):
    body = client.post("/api/validator-check").json()
    assert (body["status"], body["jurisdiction"]) == ("answer", "CA-ON")
    assert WRONG not in [c["section_id"] for c in body["citations"]]
    assert WRONG not in [c["section_id"] for c in body["card"]["citations"]]
    assert all(c["section_id"].startswith("on-esa-2000:") for c in body["citations"])
    assert body["card"]["blocked"] == EXACT
    step = generate_step(body)
    assert step["generator"] == "recorded_draft" and step["recorded_draft"] == DRAFT.name
    assert (step["fallback"], step["rejected"]) == ("cited_outside_set", [WRONG])


def test_the_endpoint_takes_no_input_that_changes_question_record_or_draft(client):
    plain = client.post("/api/validator-check").json()
    other = client.post("/api/validator-check", json={"question": "What is the minimum wage?",
                                                      "record_id": "bc-worker", "draft": "x"})
    assert other.status_code in (200, 422)
    if other.status_code == 200:
        body = other.json()
        assert (body["jurisdiction"], body["card"]["blocked"]) == (plain["jurisdiction"], plain["card"]["blocked"])


def test_a_clean_model_answer_shows_no_blocked_line(client, monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "sk-or-v1-CLEAN-TEST")
    reply = json.loads(json.dumps(RECORDED))
    reply["choices"][0]["message"]["content"] = json.dumps(
        {"answer": "Overtime starts after 44 hours in a work week.", "cited": ["on-esa-2000:s22(1)"]})
    monkeypatch.setattr(llm_client, "http_transport", lambda payload, headers, timeout: reply)
    body = client.post("/api/answer", json={"question": QUESTION, "record_id": "on-worker"}).json()
    assert generate_step(body)["answered_by"] == "llm_phrased", body["trace"]
    assert "blocked" not in body["card"]


def test_extractive_and_no_key_answers_show_no_blocked_line(client):
    body = client.post("/api/answer", json={"question": QUESTION, "record_id": "on-worker"}).json()
    assert "blocked" not in body["card"]


@pytest.mark.parametrize("reason", ["ungrounded_number", "foreign_jurisdiction", "jurisdiction_code", "content", "bad_output"])
def test_every_rejection_reason_has_a_plain_sentence(reason):
    text = LOCALE[f"blocked.{reason}"]
    assert text.startswith("Blocked:") and "{" not in text and reason not in text


def test_the_prepared_entry_says_it_is_a_recorded_prepared_draft():
    entry = next(p for p in PREPARED if p.get("check") == "validator")
    assert "Validator check" in entry["label"] and "prepared" in entry["label"] and "recorded" in entry["label"]
    assert "hand-written" in entry["label"] and "no model produced it" in entry["label"]  # pass 2, S1
    assert "model draft" not in entry["label"]
    assert entry["expect"]["status"] == "answer"


def test_the_page_sends_the_validator_entry_to_its_endpoint_and_draws_the_line_as_text():
    assert "/api/validator-check" in PAGE and "card.blocked" in PAGE
    answer_branch = PAGE[PAGE.index('if (body.status === "answer")'):PAGE.index("} else {", PAGE.index('if (body.status === "answer")'))]
    assert answer_branch.index("body.card.summary") < answer_branch.index("blocked") < answer_branch.index(
        "body.card.citations")
    assert "innerHTML" not in PAGE


# verifier pass 1 on #181 (DESIGN 5.31 after pass 1)
EXACT = ("Blocked: the draft cited BC ESA, s. 40, which is British Columbia law, not Ontario law for this "
         "question. The quoted law is shown instead.")


def test_the_demo_line_reads_exactly_as_designed(client):
    assert client.post("/api/validator-check").json()["card"]["blocked"] == EXACT


def test_the_validator_check_trace_claims_no_model_cost_or_prompt(client, monkeypatch):
    def touched(env):  # pass 2 on #181, E2: a charge would reach the owner's real budget file
        pytest.fail("the prepared draft touched the budget")
    monkeypatch.setattr("jurisengine.service.llm_phrased._default_budget", touched)
    step = generate_step(client.post("/api/validator-check").json())
    assert step["model"] is None
    assert "cost_usd" not in step and "prompt" not in step


def test_the_prepared_draft_file_says_no_model_produced_it():
    reply = json.loads(DRAFT.read_text(encoding="utf-8"))
    assert reply["model"] == "none (prepared draft)" and "no model" in reply["note"]
    assert reply["usage"]["prompt_tokens"] == reply["usage"]["completion_tokens"] == reply["usage"]["total_tokens"] == 0


class _Ref:
    def __init__(self, jurisdiction, in_force=True):
        self.jurisdiction = jurisdiction
        self.in_force_from = date(2000, 1, 1)
        self.in_force_to = None if in_force else date(2001, 1, 1)


class _Hit:
    def __init__(self, citation):
        self.citation = citation


class StubPorts:
    """lookup/section_hit over a fixed table: id -> (jurisdiction, citation or None when there is no
    hit[, in force]); in force defaults to whether there is a hit (an in-force row with no hit is a
    section with no text, #184 (1))."""
    def __init__(self, table):
        self.table = table

    def lookup(self, section_id):
        row = self.table.get(section_id)
        return _Ref(row[0], row[2] if len(row) > 2 else bool(row[1])) if row else None

    def section_hit(self, section_id, as_of):
        row = self.table.get(section_id)
        in_force = row[2] if row and len(row) > 2 else bool(row and row[1])
        return _Hit(row[1]) if row and row[1] and in_force else None  # a real port gives no hit out of force


def line(reason, rejected=(), table=None, jurisdiction="CA-ON"):
    from jurisengine.service.pipeline import Outcome
    from jurisengine.web.blocked import blocked_line
    step = {"step": "generate", "fallback": reason, **({"rejected": list(rejected)} if reason == "cited_outside_set" else {})}
    outcome = Outcome("answer", jurisdiction, "x", trace=[step])
    return blocked_line(outcome, StubPorts(table or {}), date(2026, 11, 12), LOCALE)


def test_a_federal_section_is_called_federal_law():
    text = line("cited_outside_set", ["ca-clc-1985:s174"], {"ca-clc-1985:s174": ("CA", "CLC, s. 174")})
    assert text == ("Blocked: the draft cited CLC, s. 174, which is federal law, not Ontario law for this question. "
                    "The quoted law is shown instead.")


def test_a_territory_is_named_not_called_a_province():
    text = line("cited_outside_set", ["yt-esa:s1"], {"yt-esa:s1": ("CA-YT", "YT ESA, s. 1")})
    assert "which is Yukon law" in text and "province" not in text


def test_a_draft_that_cites_nothing_says_so():
    assert line("cited_outside_set", []) == LOCALE["blocked.cited_outside_set.none"]
    assert "did not name" in LOCALE["blocked.cited_outside_set.none"]


def test_a_real_section_out_of_force_is_not_called_unloaded():
    text = line("cited_outside_set", ["on-esa-2000:s99"], {"on-esa-2000:s99": ("CA-ON", None)})
    assert text == LOCALE["blocked.cited_outside_set.not_in_force"]


def test_same_jurisdiction_not_gated_and_unknown_sections():
    assert line("cited_outside_set", ["on-esa-2000:s1"], {"on-esa-2000:s1": ("CA-ON", "ESA 2000, s. 1")}) == \
        LOCALE["blocked.cited_outside_set.not_gated"].format(cited="ESA 2000, s. 1", jurisdiction="Ontario")
    assert line("cited_outside_set", ["xx:s1"]) == LOCALE["blocked.cited_outside_set.unknown"]


def test_another_jurisdictions_section_out_of_force_is_called_its_law_not_out_of_force():
    # #184 (1): jurisdiction is decided from lookup() first; there is no hit, so no citation to name
    text = line("cited_outside_set", ["bc-esa-1996:s99"], {"bc-esa-1996:s99": ("CA-BC", None)})
    assert text == LOCALE["blocked.cited_outside_set.wrong_jurisdiction.uncited"].format(
        other="British Columbia", jurisdiction="Ontario")
    assert "British Columbia law" in text and "not in force" not in text


def test_a_cited_other_section_is_still_named_beside_an_uncited_one():
    text = line("cited_outside_set", ["bc-esa-1996:s99", "bc-esa-1996:s40"],
                {"bc-esa-1996:s99": ("CA-BC", None), "bc-esa-1996:s40": ("CA-BC", "BC ESA, s. 40")})
    assert text == LOCALE["blocked.cited_outside_set.wrong_jurisdiction"].format(
        cited="BC ESA, s. 40", other="British Columbia", jurisdiction="Ontario")


def test_an_out_of_force_section_with_a_citation_gets_no_hit_and_reads_not_in_force():
    # the stub, like the real ports, gives no hit out of force (delta on #191, N3)
    text = line("cited_outside_set", ["on-esa-2000:s98"], {"on-esa-2000:s98": ("CA-ON", "ESA 2000, s. 98", False)})
    assert text == LOCALE["blocked.cited_outside_set.not_in_force"]


def test_several_uncited_sections_read_as_several():
    # verifier pass 1 on #191, S3
    other = line("cited_outside_set", ["bc-esa-1996:s99", "ab-esc-2000:s5"],
                 {"bc-esa-1996:s99": ("CA-BC", None), "ab-esc-2000:s5": ("CA-AB", None)})
    assert other == LOCALE["blocked.cited_outside_set.wrong_jurisdiction.uncited.many"].format(
        other="British Columbia and Alberta", jurisdiction="Ontario")
    assert "sections of British Columbia and Alberta law" in other
    same = line("cited_outside_set", ["on-esa-2000:s5", "on-esa-2000:s6"],
                {"on-esa-2000:s5": ("CA-ON", None, True), "on-esa-2000:s6": ("CA-ON", None, True)})
    assert same == LOCALE["blocked.cited_outside_set.not_gated.uncited.many"].format(jurisdiction="Ontario")


def test_cited_named_and_uncited_other_jurisdiction_dropped_from_the_law_list():
    # pinned (pass 1 nit N2): the line names the cited sections' laws only
    text = line("cited_outside_set", ["bc-esa-1996:s40", "ab-esc-2000:s5"],
                {"bc-esa-1996:s40": ("CA-BC", "BC ESA, s. 40"), "ab-esc-2000:s5": ("CA-AB", None)})
    assert "which is British Columbia law" in text and "Alberta" not in text


def test_an_in_force_same_jurisdiction_section_with_no_text_is_not_called_out_of_force():
    text = line("cited_outside_set", ["on-esa-2000:s5"], {"on-esa-2000:s5": ("CA-ON", None, True)})
    assert text == LOCALE["blocked.cited_outside_set.not_gated.uncited"].format(jurisdiction="Ontario")
    assert "not in force" not in text


@pytest.mark.parametrize("reason", ["ungrounded_number", "foreign_jurisdiction", "jurisdiction_code", "content", "bad_output"])
def test_each_other_rejection_gets_its_own_sentence(reason):
    assert line(reason) == LOCALE[f"blocked.{reason}"]


@pytest.mark.parametrize("reason", ["no_key", "timeout", "api_error", "budget", None])
def test_fallbacks_that_are_not_the_validators_verdict_show_no_line(reason):
    assert line(reason) is None


def test_a_timeout_through_the_app_shows_no_line(client, monkeypatch):
    from jurisengine.service.llm_client import ApiTimeout

    def slow(payload, headers, timeout):
        raise ApiTimeout("slow")
    monkeypatch.setenv("OPENROUTER_API_KEY", "sk-or-v1-TIMEOUT-TEST")
    monkeypatch.setattr(llm_client, "http_transport", slow)
    body = client.post("/api/answer", json={"question": QUESTION, "record_id": "on-worker"}).json()
    assert generate_step(body)["fallback"] == "timeout"
    assert "blocked" not in body["card"]


def test_no_key_in_the_generator_itself_records_no_key_and_no_line():
    from jurisengine.service.llm_phrased import make_llm_phrased
    from jurisengine.service.pipeline import Outcome
    from jurisengine.web.blocked import blocked_line
    p = ports()
    hits = [p.section_hit("on-esa-2000:s22(1)", date(2026, 11, 12))]
    draft = make_llm_phrased(QUESTION, env={})(hits, "CA-ON", date(2026, 11, 12), LOCALE)
    assert draft.meta["fallback"] == "no_key"
    outcome = Outcome("answer", "CA-ON", draft.text, trace=[{"step": "generate", **draft.meta}])
    assert blocked_line(outcome, p, date(2026, 11, 12), LOCALE) is None


# Verifier pass 2 on #181 (15 Nov 2026): E1, S2, S3, N2, N3.
BC40, BC35 = ("bc-esa-1996:s40", ("CA-BC", "BC ESA, s. 40")), ("bc-esa-1996:s35", ("CA-BC", "BC ESA, s. 35"))


def test_a_retrieved_same_jurisdiction_section_is_called_not_quoted_not_not_found():
    text = line("cited_outside_set", ["on-esa-2000:s22(2)"], {"on-esa-2000:s22(2)": ("CA-ON", "ESA 2000, s. 22(2)")})
    assert text == ("Blocked: the draft cited ESA 2000, s. 22(2), which is not among the Ontario sections quoted "
                    "for this question. The quoted law is shown instead.")


def test_a_federal_question_says_not_federal_law():
    text = line("cited_outside_set", ["on-esa-2000:s22(1)"], {"on-esa-2000:s22(1)": ("CA-ON", "ESA 2000, s. 22(1)")},
                jurisdiction="CA")
    assert text == ("Blocked: the draft cited ESA 2000, s. 22(1), which is Ontario law, not federal law for this "
                    "question. The quoted law is shown instead.")


def test_two_sections_read_which_are():
    text = line("cited_outside_set", [BC40[0], BC35[0]], dict([BC40, BC35]))
    assert text == ("Blocked: the draft cited BC ESA, s. 40 and BC ESA, s. 35, which are British Columbia law, "
                    "not Ontario law for this question. The quoted law is shown instead.")


def test_three_sections_and_three_laws_join_with_commas():
    table = dict([BC40, ("ab-esc:s21", ("CA-AB", "AB ESC, s. 21")), ("ca-clc-1985:s174", ("CA", "CLC, s. 174"))])
    text = line("cited_outside_set", list(table), table)
    assert text == ("Blocked: the draft cited BC ESA, s. 40, AB ESC, s. 21 and CLC, s. 174, which are British "
                    "Columbia, Alberta and federal law, not Ontario law for this question. The quoted law is shown "
                    "instead.")


def test_two_same_jurisdiction_sections_read_which_are():
    table = {"on-esa-2000:s1": ("CA-ON", "ESA 2000, s. 1"), "on-esa-2000:s2": ("CA-ON", "ESA 2000, s. 2")}
    assert "s. 1 and ESA 2000, s. 2, which are not among the Ontario sections quoted" in         line("cited_outside_set", list(table), table)


@pytest.mark.parametrize("name", ["..", ".", "", "C:x.json", "a/b.json", r"a\b.json"])
def test_the_draft_name_must_be_a_plain_file_name(tmp_path, name):
    from jurisengine.web.validator_check import load_check
    path = tmp_path / "check.json"
    path.write_text(json.dumps({"record_id": "on-worker", "question": QUESTION, "draft": name}), encoding="utf-8")
    with pytest.raises(ValueError):
        load_check(path)


def test_the_draft_file_has_no_invented_creation_time():
    assert "created" not in json.loads(DRAFT.read_text(encoding="utf-8"))


# Verifier pass 3 on #181 (15 Nov 2026): E2, S1, S2, S3, N2.
NOT_GATED = ("on-esa-2000:s1", ("CA-ON", "ESA 2000, s. 1"))
OUT = ("on-esa-2000:s99", ("CA-ON", None))


def test_the_strongest_reason_wins_another_jurisdiction_first():
    table = dict([BC40, NOT_GATED, OUT])
    assert line("cited_outside_set", [NOT_GATED[0], OUT[0], "xx:s1", BC40[0]], table) == EXACT


def test_not_gated_beats_not_in_force_and_unknown():
    table = dict([NOT_GATED, OUT])
    assert line("cited_outside_set", [OUT[0], "xx:s1", NOT_GATED[0]], table) == \
        LOCALE["blocked.cited_outside_set.not_gated"].format(cited="ESA 2000, s. 1", jurisdiction="Ontario")


def test_not_in_force_beats_unknown():
    assert line("cited_outside_set", ["xx:s1", OUT[0]], dict([OUT])) == LOCALE["blocked.cited_outside_set.not_in_force"]


def test_a_section_cited_twice_is_named_once():
    assert line("cited_outside_set", [BC40[0], BC40[0]], dict([BC40])) == EXACT


def test_the_generator_keeps_each_rejected_id_once(client, monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "sk-or-v1-DUP-TEST")
    reply = json.loads(json.dumps(RECORDED))
    reply["choices"][0]["message"]["content"] = json.dumps(
        {"answer": "Overtime starts after 44 hours in a work week.", "cited": [WRONG, WRONG]})
    monkeypatch.setattr(llm_client, "http_transport", lambda payload, headers, timeout: reply)
    body = client.post("/api/answer", json={"question": QUESTION, "record_id": "on-worker"}).json()
    assert generate_step(body)["rejected"] == [WRONG]


def test_the_submit_handler_routes_only_the_validator_entry_to_its_endpoint():
    handler = PAGE[PAGE.index('$("ask").addEventListener("submit"'):]
    handler = handler[:handler.index("const raw = await res.text();")]
    assert 'const check = chosen && chosen.check === "validator";' in handler
    assert 'const res = check ? await fetch("/api/validator-check", { method: "POST" })' in handler


def test_the_blocked_line_and_the_split_week_breakdown_share_one_card(client, monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "sk-or-v1-SPLIT-TEST")
    reply = json.loads(json.dumps(RECORDED))
    reply["choices"][0]["message"]["content"] = json.dumps(
        {"answer": "Overtime starts after 44 hours in a work week.", "cited": [WRONG]})
    monkeypatch.setattr(llm_client, "http_transport", lambda payload, headers, timeout: reply)
    card = client.post("/api/answer", json={"question": QUESTION, "record_id": "split-on"}).json()["card"]
    assert card["blocked"] == EXACT and card["breakdown"]["total"] == 46
    answer_branch = PAGE[PAGE.index('if (body.status === "answer")'):]
    assert answer_branch.index("body.card.blocked") < answer_branch.index("body.card.breakdown") < \
        answer_branch.index("body.card.citations")


def test_the_content_sentence_says_what_the_check_found():
    assert LOCALE["blocked.content"] == ("Blocked: the draft quoted words that are not in the cited sections. "
                                         "The quoted law is shown instead.")
