"""DESIGN 5.10: the demo page. One question and one work location in, exactly one answer or
refusal out; the amount is arithmetic outside the validated text; no state between requests."""
import json
import re
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from jurisengine.web.app import create_app

ROOT = Path(__file__).resolve().parents[2]
QUESTION = "How much overtime is this employee owed this week?"


def make_client():
    return TestClient(create_app(adapter="memory", fixtures=ROOT / "data" / "corpus",
                                 seed=ROOT / "data" / "seed",
                                 records=ROOT / "data" / "demo" / "employees.json"))


@pytest.fixture(scope="module")
def client():
    return make_client()


def ask(client, **body):
    return client.post("/api/answer", json={"question": QUESTION, **body})


def cited_ids(body):
    return [c["section_id"] for c in body["citations"]]


def test_ontario_worker_is_owed_2_hours_at_one_and_a_half(client):
    body = ask(client, record_id="on-worker").json()
    assert (body["status"], body["jurisdiction"]) == ("answer", "CA-ON")
    assert "on-esa-2000:s22(1)" in cited_ids(body)
    assert (body["amount"]["owed"], body["amount"]["rate"], body["amount"]["threshold"]) == (2, 1.5, 44)


def test_bc_worker_is_owed_6_hours_with_the_first_8_rule(client):
    body = ask(client, record_id="bc-worker").json()
    assert (body["status"], body["jurisdiction"]) == ("answer", "CA-BC")
    assert "bc-esa-1996:s40(2)" in cited_ids(body)
    assert (body["amount"]["owed"], body["amount"]["rate"], body["amount"]["threshold"]) == (6, 1.5, 40)
    assert body["amount"]["capped"] is True


def test_federal_worker_is_owed_6_hours_under_the_canada_labour_code(client):
    body = ask(client, record_id="federal-worker").json()
    assert (body["status"], body["jurisdiction"]) == ("answer", "CA")
    assert {"ca-clc-1985:s169(1)", "ca-clc-1985:s174(1)"} <= set(cited_ids(body))
    assert (body["amount"]["owed"], body["amount"]["rate"], body["amount"]["threshold"]) == (6, 1.5, 40)


def test_alberta_worker_is_answered_from_the_alberta_code(client):
    body = ask(client, record_id="alberta-worker").json()
    assert (body["status"], body["jurisdiction"]) == ("answer", "CA-AB")
    assert cited_ids(body) == ["ab-esc-2000:s21(a)", "ab-esc-2000:s21(b)", "ab-esc-2000:s22(1)"]
    assert all(c.startswith("ab-esc-2000:") for c in cited_ids(body))


def test_alberta_worker_is_owed_2_hours_the_greater_of_daily_and_weekly(client):
    body = ask(client, record_id="alberta-worker").json()
    amount = body["amount"]
    assert (amount["owed"], amount["rate"], amount["threshold"]) == (2, 1.5, 44)
    assert (amount["daily_excess"], amount["weekly_excess"], amount["rule"]) == (0, 2, "greater")
    assert amount["rule_citation"] == amount["threshold_citation"] == "AB ESC, s. 21(b)"


def test_the_card_names_the_rule_that_combines_daily_and_weekly(client):
    page = client.get("/").text
    assert 'amount.rule === "greater"' in page and 'amount.rule === "daily_plus_weekly"' in page
    assert ("`Hours owed: the greater of ${amount.daily_excess} daily ` +\n"
            "        `(over ${amount.daily_threshold} a day) and ${amount.weekly_excess} weekly, as "
            "${amount.rule_citation} says.`") in page
    assert ("`Hours owed: ${amount.daily_excess} daily ` +\n"
            "        `(over ${amount.daily_threshold} a day) plus ${amount.weekly_excess} weekly; "
            "${amount.rule_citation} counts ` +\n"
            "        `only the first ${hoursOf(amount.cap)} of each day toward the week.`") in page  # #186


def test_ontario_supervisor_is_refused_not_applicable(client):
    body = ask(client, record_id="on-supervisor").json()
    assert (body["status"], body["reason_code"]) == ("refusal", "NOT_APPLICABLE")
    assert [r["citation"] for r in body["exemption_refs"]] == ["O. Reg. 285/01, s. 8(b)"]


def test_quebec_worker_is_refused_not_covered_with_no_figure(client):
    body = ask(client, record_id="quebec-worker").json()
    assert (body["status"], body["jurisdiction"], body["reason_code"]) == ("refusal", "CA-QC", "NOT_COVERED")
    assert body["amount"] is None and body["citations"] == []
    assert not re.search(r"\d+ hours", body["text"])


def test_no_place_of_work_is_unresolved_and_names_the_missing_fact(client):
    body = ask(client, record_id="no-place").json()
    assert (body["status"], body["reason_code"]) == ("refusal", "JURISDICTION_UNRESOLVED")
    assert [c["code"] for c in body["clarify"]] == ["work_location"]
    assert body["amount"] is None


@pytest.mark.parametrize("record_id", ["on-worker", "bc-worker", "federal-worker", "alberta-worker"])
def test_the_amount_never_enters_the_validated_text(client, record_id):
    body = ask(client, record_id=record_id).json()
    owed = body["amount"]["owed"]
    assert f"{owed} hours owed" not in body["text"] and "computed" not in body["text"]


@pytest.mark.parametrize("place", ["in California", "in Ontario"])
def test_a_place_in_the_question_never_moves_a_bc_record(client, place):
    body = client.post("/api/answer", json={"question": f"How much overtime is this employee owed this week {place}?",
                                            "record_id": "bc-worker"}).json()
    assert body["jurisdiction"] in ("CA-BC", None)


def test_typed_location_answers_without_an_amount(client):
    body = ask(client, location="Ontario").json()
    assert (body["status"], body["jurisdiction"], body["amount"]) == ("answer", "CA-ON", None)


@pytest.mark.parametrize("location", ["Narnia", "", "Toronto, Ontario"])
def test_an_unknown_typed_location_is_unresolved_not_a_question_back(client, location):
    body = ask(client, location=location).json()
    assert (body["status"], body["reason_code"]) == ("refusal", "JURISDICTION_UNRESOLVED")
    assert [c["code"] for c in body["clarify"]] == ["work_location"]


def test_requests_are_stateless():
    first, other = make_client(), make_client()
    a = ask(first, record_id="on-worker").json()
    ask(first, record_id="quebec-worker")
    b = ask(first, record_id="on-worker").json()
    c = ask(other, record_id="on-worker").json()
    strip = lambda body: {k: v for k, v in body.items() if k not in ("trace_id", "timings")}  # noqa: E731
    assert strip(a) == strip(b) == strip(c)
    assert a["trace_id"] != b["trace_id"]


@pytest.mark.parametrize("body, code", [
    ({"question": QUESTION}, 422),
    ({"question": QUESTION, "record_id": "on-worker", "location": "Ontario"}, 422),
    ({"question": QUESTION, "record_id": "on-worker", "hours": [80]}, 422),
    ({"question": QUESTION, "record_id": "on-worker", "role": "manager"}, 422),
    ({"question": QUESTION, "record_id": "nobody"}, 404),
])
def test_request_validation(client, body, code):
    assert client.post("/api/answer", json=body).status_code == code


def test_trace_link_returns_the_stored_trace(client):
    body = ask(client, record_id="on-worker").json()
    trace = client.get(f"/api/trace/{body['trace_id']}").json()
    assert trace["request"]["person_id"] == "p-ana"
    assert trace["outcome"]["citations"] == body["citations"]
    assert client.get("/api/trace/00000000-0000-0000-0000-000000000000").status_code == 404


def test_every_answer_carries_step_timings(client):
    timings = ask(client, record_id="on-worker").json()["timings"]
    assert {"resolve", "retrieve", "validate", "total"} <= set(timings)


def test_the_page_has_the_inputs_and_no_external_scripts_or_secrets(client):
    page = client.get("/")
    assert page.status_code == 200 and "text/html" in page.headers["content-type"]
    html = page.text
    assert 'id="question"' in html and 'id="record"' in html and 'id="location"' in html
    assert not re.search(r"<script[^>]*\bsrc\s*=", html, re.I)
    assert not re.search(r"postgres(ql)?://|JRAG_DATABASE_URL", html, re.I)
    records = client.get("/api/records").json()
    assert [r["id"] for r in records] == ["on-worker", "bc-worker", "on-supervisor", "quebec-worker",
                                         "no-place", "federal-worker", "alberta-worker",
                                         "split-on", "split-qc", "split-unknown", "split-three", "remote-qc"]  # 5.30
    assert all(set(r) == {"id", "label"} for r in records)


def custom_client(tmp_path, records):
    path = tmp_path / "records.json"
    path.write_text(json.dumps(records), encoding="utf-8")
    return TestClient(create_app(adapter="memory", fixtures=ROOT / "data" / "corpus",
                                 seed=ROOT / "data" / "seed", records=path))


def record(rid, person, employer, hours, role=None):
    return {"id": rid, "label": rid, "person_id": person, "employer_id": employer, "role": role,
            "hours": hours, "as_of": "2026-11-12"}


def test_a_long_day_shows_the_daily_note_from_the_live_federal_citations(tmp_path):
    client = custom_client(tmp_path, [record("long", "p-chen", "e-bank", [10, 8, 8, 8, 8, 0, 0])])
    amount = ask(client, record_id="long").json()["amount"]
    assert amount["daily_note"] is True and amount["rule"] == "weekly"


def test_bc_trap_days_owe_8_from_the_live_citations(tmp_path):
    # DESIGN 5.10 test 4 (14 Nov 2026): four 10-hour days and a 6-hour day, 46 hours
    client = custom_client(tmp_path, [record("trap", "p-ben", "e-bc", [10, 10, 10, 10, 6, 0, 0])])
    amount = ask(client, record_id="trap").json()["amount"]
    assert (amount["owed"], amount["daily_excess"], amount["weekly_excess"]) == (8, 8, 0)
    assert amount["rule"] == "daily_plus_weekly" and amount["daily_note"] is False


def test_alberta_trap_days_owe_8_from_the_live_citations(tmp_path):
    client = custom_client(tmp_path, [record("trap", "p-abw", "e-abw", [10, 10, 10, 10, 6, 0, 0])])
    amount = ask(client, record_id="trap").json()["amount"]
    assert (amount["owed"], amount["daily_excess"], amount["weekly_excess"], amount["rule"]) == (8, 8, 2, "greater")


@pytest.mark.parametrize("role", ["cashier", "Supervisor"])
def test_a_record_role_outside_the_closed_set_is_refused_at_load(tmp_path, role):
    with pytest.raises(ValueError):
        custom_client(tmp_path, [record("r", "p-gus", "e-on", [8] * 5 + [0, 0], role=role)])


@pytest.mark.parametrize("location", ["CA", "ca", "California"])
def test_a_bare_country_code_or_a_state_is_not_federal(client, location):
    body = ask(client, location=location).json()
    assert (body["status"], body["reason_code"]) == ("refusal", "JURISDICTION_UNRESOLVED")


def test_canada_federal_by_name_answers_federally(client):
    assert ask(client, location="Canada (federal)").json()["jurisdiction"] == "CA"


@pytest.mark.parametrize("body", [{"record_id": "no-place"}, {"location": "Narnia"}])
def test_the_missing_fact_is_a_statement_not_a_question(client, body):
    out = ask(client, **body).json()
    assert out["missing"] and all(not m.rstrip().endswith("?") for m in out["missing"])
    page = client.get("/").text
    assert "\"Missing fact: \" + m" in page and "body.missing" in page


@pytest.mark.parametrize("body", [
    {"record_id": "on-supervisor"}, {"record_id": "quebec-worker"}, {"record_id": "no-place"},
    {"location": "Narnia"}, {"location": "Ontario"},
])
def test_no_refusal_and_no_typed_location_carries_an_amount(client, body):
    assert ask(client, **body).json()["amount"] is None


@pytest.mark.parametrize("record_id", ["on-worker", "bc-worker", "federal-worker"])
def test_the_answer_text_and_citations_are_the_pipelines_unchanged(client, record_id):
    from jurisengine.service.adapters import open_ports
    from jurisengine.service.locale import load_locale
    from jurisengine.service.pipeline import Request, answer
    from jurisengine.web.records import load_records
    rec = load_records(ROOT / "data" / "demo" / "employees.json")[record_id]
    body = ask(client, record_id=record_id).json()
    with open_ports("memory", ROOT / "data" / "corpus", ROOT / "data" / "seed", "en") as ports:
        direct = answer(Request(QUESTION, rec.person_id, rec.employer_id, None, rec.as_of, role=rec.role),
                        ports, load_locale("en"))
    assert (body["text"], body["citations"]) == (direct.text, direct.citations)


@pytest.mark.parametrize("field", ["record_id", "location"])
def test_inputs_are_length_limited(client, field):
    assert client.post("/api/answer", json={"question": QUESTION, field: "x" * 101}).status_code == 422


def test_the_card_renders_caveats_condition_and_threshold_text(client):
    page = client.get("/").text
    # 5.25 (15 Nov) amends 5.10: the threshold block quote left the card; its snippet is on the
    # citation line, and threshold_text stays in the response
    for needle in ("caveats", "every hour worked counts toward the weekly total", "amount.cap"):
        assert needle in page
    body = ask(client, record_id="federal-worker").json()
    assert "forty hours in a week" in body["amount"]["threshold_text"]


@pytest.mark.parametrize("question, code", [
    ("", 422), ("   ", 422), ("x" * 500, 200), ("x" * 501, 422),
])
def test_the_question_is_one_to_500_characters(client, question, code):
    assert client.post("/api/answer", json={"question": question, "location": "Ontario"}).status_code == code


def test_a_daily_question_gets_no_weekly_amount(client):
    """Only a question placed in weekly overtime, with no fallback, gets the weekly figure."""
    body = client.post("/api/answer", json={"question": "Is daily overtime owed after 8 hours a day?",
                                            "record_id": "on-worker"}).json()
    assert body["status"] == "answer" and body["amount"] is None


def test_the_card_says_when_no_rate_is_stated_and_shows_missing_facts(client):
    page = client.get("/").text
    assert "no rate is stated in the cited sections" in page
    assert '"Missing fact: " + m' in page and "body.missing" in page
    labels = [r["label"] for r in client.get("/api/records").json()]
    assert len(labels) == 12 and all(labels)  # 7 + five split-week records (5.30)


def test_an_empty_records_file_is_refused(tmp_path):
    with pytest.raises(ValueError):
        custom_client(tmp_path, [])
