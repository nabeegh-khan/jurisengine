"""DESIGN 5.30: a week split between Montreal and Toronto. One statute governs all 46 hours; the
card's breakdown shows the hours by place, the governing law and section, and the overtime, all
computed in code."""
import json
from dataclasses import replace
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from jurisengine.service import llm_client
from jurisengine.service.memory_ports import MemoryPorts
from jurisengine.service.scope_rules import work_set
from jurisengine.web.app import create_app
from jurisengine.web.breakdown import breakdown
from jurisengine.web.records import load_records

ROOT = Path(__file__).resolve().parents[2]
RECORDS = ROOT / "data" / "demo" / "employees.json"
QUESTION = "How much overtime is this employee owed this week?"
RECORDED = json.loads((ROOT / "tests" / "fixtures" / "openrouter_reply.json").read_text(encoding="utf-8"))
LOCALE = json.loads((ROOT / "locales" / "en.json").read_text(encoding="utf-8"))
PAGE = (ROOT / "src" / "jurisengine" / "web" / "page.html").read_text(encoding="utf-8")
ROWS = [{"place": "Montreal", "jurisdiction_name": "Quebec", "hours": 20},
        {"place": "Toronto", "jurisdiction_name": "Ontario", "hours": 26}]


@pytest.fixture(scope="module")
def client():
    return TestClient(create_app(adapter="memory", fixtures=ROOT / "data" / "corpus",
                                 seed=ROOT / "data" / "seed", records=RECORDS))


def ask(c, record_id):
    return c.post("/api/answer", json={"question": QUESTION, "record_id": record_id}).json()


@pytest.fixture(autouse=True)
def no_model(monkeypatch):
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)


def test_a_ontario_based_worker_is_under_ontario_for_all_46_hours(client):
    body = ask(client, "split-on")
    assert (body["status"], body["jurisdiction"]) == ("answer", "CA-ON")
    assert (body["amount"]["worked"], body["amount"]["threshold"], body["amount"]["owed"]) == (46, 44, 2)
    assert body["amount"]["rate"] == 1.5
    b = body["card"]["breakdown"]
    assert b["rows"] == ROWS and b["total"] == 46
    assert b["governing"] == "Ontario"
    assert b["decided_by"]["citation"] == "ESA 2000, s. 3(1)"
    assert b["decided_by"]["reason"] == LOCALE["breakdown.reason.on_home_base"]
    assert "(b)" in b["decided_by"]["reason"]
    assert (b["threshold"], b["overtime"], b["rate"]) == (44, 2, 1.5)
    assert b["note"] == LOCALE["breakdown.note.answer"].format(threshold=44, total=46)
    resolve_step = next(s for s in body["trace"] if s["step"] == "resolve")
    assert resolve_step["answered"] == {"on_home_base": True, "qc_employer_presence": False}


def test_b_quebec_based_employer_resolves_to_quebec_and_refuses_with_the_breakdown(client):
    body = ask(client, "split-qc")
    assert (body["status"], body["jurisdiction"], body["reason_code"]) == ("refusal", "CA-QC", "NOT_COVERED")
    assert body["amount"] is None
    b = body["card"]["breakdown"]
    assert b["rows"] == ROWS and b["total"] == 46
    assert b["governing"] == "Quebec"
    assert b["decided_by"]["citation"] == "ALS, s. 2"
    assert b["decided_by"]["reason"] == LOCALE["breakdown.reason.qc_als_s2"]
    assert (b["threshold"], b["overtime"], b["rate"]) == (None, None, None)
    assert b["note"] == LOCALE["breakdown.note.not_covered"].format(governing="Quebec", total=46)
    assert body["card"]["lead"] == body["text"]  # 5.25's refusal card is unchanged around it


def test_c_unknown_home_base_asks_and_never_guesses(client):
    body = ask(client, "split-unknown")
    assert (body["status"], body["reason_code"], body["jurisdiction"]) == (
        "refusal", "JURISDICTION_UNRESOLVED", None)
    assert [c["code"] for c in body["clarify"]] == ["on_home_base"]
    assert body["missing"] == [LOCALE["fact.on_home_base"]]
    b = body["card"]["breakdown"]
    assert b["rows"] == ROWS and b["total"] == 46
    assert (b["governing"], b["decided_by"], b["threshold"], b["overtime"]) == (None, None, None, None)
    assert b["note"] == LOCALE["breakdown.note.unresolved"].format(total=46)


def test_d_model_text_never_reaches_the_breakdown(client, monkeypatch, tmp_path):
    extractive = ask(client, "split-on")["card"]["breakdown"]
    monkeypatch.setenv("OPENROUTER_API_KEY", "sk-or-v1-SPLIT-TEST")
    monkeypatch.setenv("JRAG_COSTS_PATH", str(tmp_path / "costs.json"))
    reply = json.loads(json.dumps(RECORDED))
    reply["choices"][0]["message"]["content"] = json.dumps(
        {"answer": "Overtime starts after 44 hours in a work week.", "cited": ["on-esa-2000:s22(1)"]})
    monkeypatch.setattr(llm_client, "http_transport", lambda payload, headers, timeout: reply)
    phrased = ask(client, "split-on")
    assert phrased["generator"] == "llm_phrased", phrased["trace"]
    assert phrased["card"]["breakdown"] == extractive


def test_d_breakdown_reads_no_text_from_the_outcome():
    # the builder itself: rewrite every text the model could touch; nothing on the breakdown moves
    from jurisengine.service.pipeline import Outcome
    record = load_records(RECORDS)["split-on"]
    trace = [{"step": "resolve", "jurisdiction": "CA-ON", "considered": ["work_location"],
              "answered": {"on_home_base": True, "qc_employer_presence": False}},
             {"step": "generate", "answered_by": "llm_phrased", "summary": "Montreal 99 hours, Toronto 1, owed 7."}]
    outcome = Outcome("answer", "CA-ON", "Montreal 99 hours, Toronto 1 hour, 7 hours owed at 3 times.",
                      trace=trace)
    amount = {"threshold": 44, "owed": 2, "rate": 1.5}
    first = breakdown(record, outcome, amount, "ESA 2000, s. 3(1)", LOCALE)
    other = replace(outcome, text="Quebec 40 hours.",
                    trace=[trace[0], {**trace[1], "summary": "Toronto 46 hours, 12 owed."}])
    assert breakdown(record, other, amount, "ESA 2000, s. 3(1)", LOCALE) == first
    assert first["rows"] == ROWS and first["overtime"] == 2


def test_no_breakdown_for_a_record_without_shifts(client):
    assert "breakdown" not in ask(client, "on-worker")["card"]


def test_the_stored_trace_keeps_the_answered_facts(client):
    body = ask(client, "split-on")
    stored = client.get(f"/api/trace/{body['trace_id']}").json()["request"]
    assert stored["answered"] == [["on_home_base", True], ["qc_employer_presence", False]]


def test_each_split_record_works_where_the_seed_says(client):
    ports = MemoryPorts.from_files(sorted((ROOT / "data" / "corpus").glob("*.txt")), ROOT / "data" / "seed", "en")
    split = [r for r in load_records(RECORDS).values() if r.shifts]
    assert {r.id for r in split} == {"split-on", "split-qc", "split-unknown", "split-three", "remote-qc"}
    for r in split:
        facts = ports.facts(r.person_id, r.employer_id)
        assert {s.jurisdiction for s in r.shifts} == work_set(facts, r.as_of, r.as_of), r.id


def _write(tmp_path, **extra):
    raw = {"id": "x", "label": "x", "person_id": "p-sol", "employer_id": "e-on", "role": None,
           "hours": [8, 0, 0, 0, 0, 0, 0], "as_of": "2026-11-12", **extra}
    path = tmp_path / "records.json"
    path.write_text(json.dumps([raw]), encoding="utf-8")
    return path


def test_shifts_must_add_up_to_each_days_hours(tmp_path):
    shifts = [{"day": 0, "place": "Toronto", "jurisdiction": "CA-ON", "hours": 7}]
    with pytest.raises(ValueError, match="shifts"):
        load_records(_write(tmp_path, shifts=shifts))


def test_a_shift_needs_a_known_jurisdiction_and_a_day_of_the_week(tmp_path):
    with pytest.raises(ValueError, match="shifts"):
        load_records(_write(tmp_path, shifts=[{"day": 0, "place": "Paris", "jurisdiction": "FR", "hours": 8}]))
    with pytest.raises(ValueError, match="shifts"):
        load_records(_write(tmp_path, shifts=[{"day": 7, "place": "Toronto", "jurisdiction": "CA-ON", "hours": 8}]))


def test_answered_takes_only_clarifying_fact_codes_and_booleans(tmp_path):
    with pytest.raises(ValueError, match="answered"):
        load_records(_write(tmp_path, answered={"hours_in_ontario": True}))
    with pytest.raises(ValueError, match="answered"):
        load_records(_write(tmp_path, answered={"on_home_base": "yes"}))


def test_the_page_draws_the_breakdown_as_text_under_the_summary():
    assert "card.breakdown" in PAGE
    answer_branch = PAGE[PAGE.index('if (body.status === "answer")'):PAGE.index("} else {")]
    assert answer_branch.index("body.card.summary") < answer_branch.index("breakdown") < answer_branch.index(
        "body.card.citations")
    assert "innerHTML" not in PAGE


def scope_citation(rule):
    ports = MemoryPorts.from_files(sorted((ROOT / "data" / "corpus").glob("*.txt")), ROOT / "data" / "seed", "en")
    return ports.instruments_for_rules((rule,))[0].scope_citation


def test_e_three_provinces_ontario_governs_all_45_hours_and_the_overlap_is_named(client):
    body = ask(client, "split-three")
    assert (body["status"], body["jurisdiction"]) == ("answer", "CA-ON")
    assert (body["amount"]["worked"], body["amount"]["threshold"], body["amount"]["owed"]) == (45, 44, 1)
    b = body["card"]["breakdown"]
    assert b["rows"] == [{"place": "Montreal", "jurisdiction_name": "Quebec", "hours": 20},
                         {"place": "Toronto", "jurisdiction_name": "Ontario", "hours": 15},
                         {"place": "Vancouver", "jurisdiction_name": "British Columbia", "hours": 10}]
    assert b["total"] == 45 and (b["threshold"], b["overtime"], b["rate"]) == (44, 1, 1.5)
    assert (b["governing"], b["decided_by"]["citation"]) == ("Ontario", "ESA 2000, s. 3(1)")
    assert b["others"] == [
        {"name": "Quebec", "citation": scope_citation("qc_als_s2"), "hours": 20,
         "text": LOCALE["breakdown.other.qc_employer_presence"].format(hours=20)},
        {"name": "British Columbia", "citation": scope_citation("sufficient_connection"), "hours": 10,
         "text": LOCALE["breakdown.other.bc_connection"].format(hours=10)}]
    assert b["looks_to"] == []  # a law governs: nowhere else to look
    assert b["note"] == LOCALE["breakdown.note.answer"].format(threshold=44, total=45)


def test_a_the_quebec_days_of_the_ontario_week_are_named_too(client):
    b = ask(client, "split-on")["card"]["breakdown"]
    assert [(o["name"], o["hours"]) for o in b["others"]] == [("Quebec", 20)]


def test_f_remote_quebec_home_employer_not_in_quebec_names_the_law_it_looks_to(client):
    body = ask(client, "remote-qc")
    assert (body["status"], body["reason_code"], body["jurisdiction"]) == (
        "refusal", "JURISDICTION_UNRESOLVED", None)
    assert body["clarify"] == [] and body["amount"] is None  # nothing left to ask; never a guess
    b = body["card"]["breakdown"]
    assert b["rows"] == [{"place": "Home office, Sherbrooke", "jurisdiction_name": "Quebec", "hours": 40}]
    assert (b["governing"], b["decided_by"], b["overtime"]) == (None, None, None)
    assert b["others"] == [{"name": "Quebec", "citation": scope_citation("qc_als_s2"), "hours": 40,
                            "text": LOCALE["breakdown.other.qc_employer_presence"].format(hours=40)}]
    assert "Marchetta" in b["others"][0]["text"] and "home" in b["others"][0]["text"]
    assert b["looks_to"] == [{"name": "Ontario", "citation": "ESA 2000, s. 3(1)",
                              "text": LOCALE["breakdown.looks_to.work_location"]}]
    assert b["note"] == LOCALE["breakdown.note.none"].format(total=40)


def test_the_page_draws_other_laws_and_where_it_looks_as_text():
    fn = PAGE[PAGE.index("function splitWeek"):PAGE.index("function render")]
    assert "b.others" in fn and "b.looks_to" in fn and "innerHTML" not in fn


# verifier pass 1 on #176 (DESIGN 5.30 after pass 1)
def custom(tmp_path, *records, raise_errors=True):
    path = tmp_path / "records.json"
    path.write_text(json.dumps(list(records)), encoding="utf-8")
    return TestClient(create_app(adapter="memory", fixtures=ROOT / "data" / "corpus",
                                 seed=ROOT / "data" / "seed", records=path),
                      raise_server_exceptions=raise_errors)


def shipped(rid, **change):
    raw = next(r for r in json.loads(RECORDS.read_text(encoding="utf-8")) if r["id"] == rid)
    return {**raw, **change}


def test_two_statutes_applying_never_reads_as_no_statute(tmp_path):
    # Quebec employer (s. 2 applies) and home base in Ontario (s. 3(1)(b) applies): dual jurisdiction
    c = custom(tmp_path, shipped("split-qc", answered={"on_home_base": True}))
    body = ask(c, "split-qc")
    assert (body["reason_code"], body["clarify"]) == ("JURISDICTION_UNRESOLVED", [])
    b = body["card"]["breakdown"]
    assert b["looks_to"] == []
    assert b["note"] == LOCALE["breakdown.note.several"].format(laws="Ontario and Quebec", total=46)


def test_shifts_that_disagree_with_the_employment_record_fail_the_request(tmp_path):
    shifts = [dict(s) for s in shipped("split-on")["shifts"]]
    shifts[-1]["place"], shifts[-1]["jurisdiction"] = "Vancouver", "CA-BC"
    c = custom(tmp_path, shipped("split-on", shifts=shifts), raise_errors=False)
    assert c.post("/api/answer", json={"question": QUESTION, "record_id": "split-on"}).status_code == 500


def test_a_shift_is_never_in_the_federal_jurisdiction(tmp_path):
    with pytest.raises(ValueError, match="shifts"):
        load_records(_write(tmp_path, shifts=[{"day": 0, "place": "Toronto", "jurisdiction": "CA", "hours": 8}]))


@pytest.mark.parametrize("bad", [{"hours": True}, {"hours": "8"}, {"day": 0.0}, {"day": True}])
def test_shift_day_and_hours_have_strict_types(tmp_path, bad):
    shift = {"day": 0, "place": "Toronto", "jurisdiction": "CA-ON", "hours": 8, **bad}
    with pytest.raises(ValueError, match="shifts"):
        load_records(_write(tmp_path, shifts=[shift]))


def test_shift_sums_allow_float_rounding(tmp_path):
    raw = {"id": "x", "label": "x", "person_id": "p-sol", "employer_id": "e-on", "role": None,
           "hours": [0.3, 0, 0, 0, 0, 0, 0], "as_of": "2026-11-12",
           "shifts": [{"day": 0, "place": "Toronto", "jurisdiction": "CA-ON", "hours": 0.1},
                      {"day": 0, "place": "Montreal", "jurisdiction": "CA-QC", "hours": 0.2}]}
    path = tmp_path / "records.json"
    path.write_text(json.dumps([raw]), encoding="utf-8")
    assert len(load_records(path)["x"].shifts) == 2


def test_one_province_week_does_not_talk_about_splitting(tmp_path):
    shifts = [{"day": d, "place": "Toronto", "jurisdiction": "CA-ON", "hours": h}
              for d, h in enumerate([8, 8, 8, 8, 8, 6]) ]
    rec = {"id": "one", "label": "one", "person_id": "p-ana", "employer_id": "e-on", "role": None,
           "hours": [8, 8, 8, 8, 8, 6, 0], "as_of": "2026-11-12", "shifts": shifts}
    b = ask(custom(tmp_path, rec), "one")["card"]["breakdown"]
    assert b["note"] == LOCALE["breakdown.note.answer.one"].format(threshold=44, total=46)


def test_an_existing_record_has_no_answered_key_in_its_trace(client):
    step = next(s for s in ask(client, "on-worker")["trace"] if s["step"] == "resolve")
    assert "answered" not in step


def test_other_laws_speak_of_the_whole_week_not_apportioned_hours(client):
    for rid in ("split-on", "split-qc", "split-three", "remote-qc"):
        for o in ask(client, rid)["card"]["breakdown"]["others"]:
            assert "whole week" in o["text"] and " also " not in o["text"], (rid, o["text"])
    assert "wholly or partly" in LOCALE["breakdown.reason.qc_als_s2"]


# verifier pass 2 on #176
def test_looks_to_never_says_no_hours_were_worked_where_some_were(tmp_path):
    rec = shipped("split-three", answered={"on_home_base": False, "qc_employer_presence": False,
                                           "bc_connection": False})
    b = ask(custom(tmp_path, rec), "split-three")["card"]["breakdown"]
    assert b["note"] == LOCALE["breakdown.note.none"].format(total=45)
    assert b["looks_to"] == []  # Ontario hours exist: Ontario is named under others instead
    assert [o["name"] for o in b["others"]] == ["Quebec", "Ontario", "British Columbia"]


def test_a_refusal_under_a_loaded_governing_law_never_says_its_text_is_not_loaded(client):
    body = client.post("/api/answer", json={"question": "What does the California Labor Code say about overtime?",
                                           "record_id": "split-on"}).json()
    assert (body["reason_code"], body["jurisdiction"]) == ("NOT_COVERED", "CA-ON")
    assert body["card"]["breakdown"]["note"] == LOCALE["breakdown.note.governs"].format(total=46)


def outcome_with(considered, clarify=()):
    from jurisengine.service.pipeline import Outcome
    return Outcome("refusal", None, "x", reason_code="JURISDICTION_UNRESOLVED",
                   trace=[{"step": "resolve", "jurisdiction": None, "considered": list(considered),
                           "clarify": list(clarify)}])


def test_the_unresolved_note_names_the_laws_still_in_play():
    record = load_records(RECORDS)["split-on"]
    one = breakdown(record, outcome_with(["place_of_work_ab"]), None, None, LOCALE)
    assert one["note"] == LOCALE["breakdown.note.one_open"].format(law="Alberta", total=46)
    two = breakdown(record, outcome_with(["work_location", "qc_als_s2"]), None, None, LOCALE)
    assert two["note"] == LOCALE["breakdown.note.several"].format(laws="Ontario and Quebec", total=46)


def test_mismatched_shifts_fail_before_anything_is_answered_or_stored(tmp_path, monkeypatch):
    import jurisengine.web.app as web_app
    calls = []
    monkeypatch.setattr(web_app, "answer", lambda *a, **k: calls.append(a))
    shifts = [dict(s) for s in shipped("split-on")["shifts"]]
    shifts[-1]["place"], shifts[-1]["jurisdiction"] = "Vancouver", "CA-BC"
    c = custom(tmp_path, shipped("split-on", shifts=shifts), raise_errors=False)
    assert c.post("/api/answer", json={"question": QUESTION, "record_id": "split-on"}).status_code == 500
    assert calls == []


@pytest.mark.parametrize("extra", [{"shifts": {"day": 0}}, {"shifts": ["Toronto"]}, {"shifts": None},
                                   {"answered": ["on_home_base"]}, {"answered": None}])
def test_malformed_shifts_or_answers_are_value_errors(tmp_path, extra):
    with pytest.raises(ValueError):
        load_records(_write(tmp_path, **extra))


def one_place(rid, person, employer, place, jurisdiction, **extra):
    shifts = [{"day": d, "place": place, "jurisdiction": jurisdiction, "hours": h}
              for d, h in enumerate([8, 8, 8, 8, 8, 6])]
    return {"id": rid, "label": rid, "person_id": person, "employer_id": employer, "role": None,
            "hours": [8, 8, 8, 8, 8, 6, 0], "as_of": "2026-11-12", "shifts": shifts, **extra}


def test_federal_week_is_governed_by_the_code_with_its_forty_hours(tmp_path):
    b = ask(custom(tmp_path, one_place("fed", "p-chen", "e-bank", "Ottawa", "CA-ON")), "fed")["card"]["breakdown"]
    assert (b["governing"], b["threshold"], b["overtime"]) == ("Canada (federal)", 40, 6)
    assert b["decided_by"]["reason"] == LOCALE["breakdown.reason.federal_work"]


def test_every_governing_rule_has_a_reason(tmp_path):
    c = custom(tmp_path, one_place("bc", "p-ben", "e-bc", "Vancouver", "CA-BC"),
               one_place("ab", "p-abw", "e-abw", "Calgary", "CA-AB"))
    assert ask(c, "bc")["card"]["breakdown"]["decided_by"]["reason"] == LOCALE["breakdown.reason.sufficient_connection"]
    assert ask(c, "ab")["card"]["breakdown"]["decided_by"]["reason"] == LOCALE["breakdown.reason.place_of_work"]


def test_a_quebec_presence_answered_true_gives_the_quebec_reason(tmp_path):
    rec = shipped("split-unknown", answered={"on_home_base": False, "qc_employer_presence": True})
    b = ask(custom(tmp_path, rec), "split-unknown")["card"]["breakdown"]
    assert (b["governing"], b["decided_by"]["reason"]) == ("Quebec", LOCALE["breakdown.reason.qc_employer_presence"])


def test_the_page_draws_the_breakdown_under_the_refusal_lead():
    refusal_branch = PAGE[PAGE.index("} else {", PAGE.index('if (body.status === "answer")')):]
    assert refusal_branch.index("body.text") < refusal_branch.index("breakdown") < refusal_branch.index("reason_code")


# verifier pass 3 on #176
def test_alberta_greater_rule_never_reads_as_hours_over_the_weekly_threshold(tmp_path):
    rec = one_place("ab", "p-abw", "e-abw", "Calgary", "CA-AB")
    rec["hours"] = [10, 10, 10, 10, 0, 0, 0]
    rec["shifts"] = [{"day": d, "place": "Calgary", "jurisdiction": "CA-AB", "hours": 10} for d in range(4)]
    body = ask(custom(tmp_path, rec), "ab")
    assert body["amount"]["rule"] == "greater"
    b = body["card"]["breakdown"]
    assert (b["threshold"], b["overtime"], b["rule"]) == (None, body["amount"]["owed"], "greater")
    assert b["note"] == LOCALE["breakdown.note.rule.one"].format(total=40)


def test_bc_daily_cap_never_reads_as_hours_over_the_weekly_threshold(tmp_path):
    rec = one_place("bc", "p-ben", "e-bc", "Vancouver", "CA-BC")
    rec["hours"] = [10, 10, 10, 10, 6, 0, 0]
    rec["shifts"] = [{"day": d, "place": "Vancouver", "jurisdiction": "CA-BC", "hours": h}
                     for d, h in enumerate([10, 10, 10, 10, 6])]
    body = ask(custom(tmp_path, rec), "bc")
    assert body["amount"]["capped"] is True
    b = body["card"]["breakdown"]
    assert b["threshold"] is None and b["overtime"] == body["amount"]["owed"]
    assert b["note"] == LOCALE["breakdown.note.rule.one"].format(total=46)


def test_quebec_by_residence_gives_the_outside_quebec_reason(tmp_path):
    import shutil
    seed = tmp_path / "seed"
    shutil.copytree(ROOT / "data" / "seed", seed)
    with open(seed / "person.csv", "a", encoding="utf-8") as f:
        f.write("p-xq\n")
    with open(seed / "person_residence.csv", "a", encoding="utf-8") as f:
        f.write("p-xq,CA-QC,residence,2025-01-01,\np-xq,CA-QC,domicile,2025-01-01,\n")
    with open(seed / "employment_event.csv", "a", encoding="utf-8") as f:
        f.write("ev90,p-xq,e-qc,l-tor,hire,false,CA-QC,2025-01-01,\nev91,p-xq,e-qc,l-van,transfer,false,,2025-01-01,\n")
    shifts = [{"day": d, "place": p, "jurisdiction": j, "hours": h} for d, p, j, h in
              [(0, "Toronto", "CA-ON", 8), (1, "Toronto", "CA-ON", 8), (2, "Toronto", "CA-ON", 8),
               (3, "Vancouver", "CA-BC", 8), (4, "Vancouver", "CA-BC", 8), (5, "Toronto", "CA-ON", 6)]]
    rec = {"id": "xq", "label": "xq", "person_id": "p-xq", "employer_id": "e-qc", "role": None,
           "hours": [8, 8, 8, 8, 8, 6, 0], "as_of": "2026-11-12", "shifts": shifts,
           "answered": {"on_home_base": False, "bc_connection": False}}
    path = tmp_path / "records.json"
    path.write_text(json.dumps([rec]), encoding="utf-8")
    c = TestClient(create_app(adapter="memory", fixtures=ROOT / "data" / "corpus", seed=seed, records=path))
    b = ask(c, "xq")["card"]["breakdown"]
    assert b["governing"] == "Quebec"
    assert b["decided_by"]["reason"] == LOCALE["breakdown.reason.qc_als_s2.outside"]


@pytest.mark.parametrize("j", [["CA-ON"], {"code": "CA-ON"}, 7])
def test_a_shift_jurisdiction_must_be_a_code_string(tmp_path, j):
    with pytest.raises(ValueError, match="shifts"):
        load_records(_write(tmp_path, shifts=[{"day": 0, "place": "Toronto", "jurisdiction": j, "hours": 8}]))


def test_the_prototype_reason_covers_territories():
    assert "province or territory" in LOCALE["breakdown.reason.place_of_work"]
