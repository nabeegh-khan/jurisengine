"""DESIGN 5.11: the inspection view of one stored answer, read from its trace, in a fixed order."""
import re
from pathlib import Path

import pytest

from jurisengine.service.adapters import open_ports
from jurisengine.service.cli import main
from jurisengine.service.demo import load_scenes
from jurisengine.service.generators import generator_named
from jurisengine.service.inspect import format_inspection
from jurisengine.service.locale import load_locale
from jurisengine.service.pipeline import Request, answer
from jurisengine.service.trace_store import MemoryTraceStore

ROOT = Path(__file__).resolve().parents[2]
HEADINGS = ("jurisdiction:", "filter:", "retrieved:", "citations:", "outcome:")


@pytest.fixture(scope="module")
def stored():
    """Each demo scene answered once and stored, as the demo and the page do (5.9, 5.10)."""
    scenes = {s.id: s for s in load_scenes(ROOT / "data" / "demo" / "scenes.json")}
    store, ids = MemoryTraceStore(), {}
    with open_ports("memory", ROOT / "data" / "corpus", ROOT / "data" / "seed", "en") as ports:
        for sid in ("on-worker", "quebec-worker", "blocked-citation"):
            s = scenes[sid]
            request = Request(s.question, s.person, s.employer, s.jurisdiction, s.as_of)
            ids[sid] = store.put(request, answer(request, ports, load_locale("en"), generator_named(s.generator)))
        yield store, ids, ports


def view(stored, sid):
    store, ids, _ = stored
    request, outcome = store.get(ids[sid])
    return format_inspection(request, outcome)


def block(text, heading):
    start = text.index(heading)
    later = [text.index(h) for h in HEADINGS if text.index(h) > start]
    return text[start:min(later) if later else len(text)]


@pytest.mark.parametrize("sid", ["on-worker", "quebec-worker", "blocked-citation"])
def test_the_five_blocks_appear_in_order(stored, sid):
    text = view(stored, sid)
    positions = [text.index(h) for h in HEADINGS]
    assert positions == sorted(positions)


def test_an_answer_shows_resolution_filter_hits_and_ok_citations(stored):
    text = view(stored, "on-worker")
    assert "CA-ON" in block(text, "jurisdiction:") and "ESA 2000, s. 3(1)" in block(text, "jurisdiction:")
    flt = block(text, "filter:")
    assert "jurisdiction=CA-ON" in flt and "in force on 2026-11-12" in flt and "consolidation window (2026-01-01/2026-11-12)" in flt
    hits = block(text, "retrieved:")
    assert re.search(r"on-esa-2000:s22\(1\) pinned", hits)
    assert re.search(r"\S+ score=\d", hits)
    cites = block(text, "citations:")
    assert re.search(r"on-esa-2000:s22\(1\) .* ok$", cites, re.M)
    assert "outcome: answer" in text


def test_a_refusal_before_generation_says_so(stored):
    text = view(stored, "quebec-worker")
    assert "CA-QC" in block(text, "jurisdiction:")
    assert "none (refused before generation)" in block(text, "citations:")
    assert "outcome: refusal NOT_COVERED" in text
    assert load_locale("en")["reason.NOT_COVERED"] in text


def test_a_refusal_at_validation_names_the_problem_per_citation(stored):
    text = view(stored, "blocked-citation")
    assert re.search(r"on-esa-2000:\S+ .*not_retrieved", block(text, "citations:"))
    assert "outcome: refusal CITATION_INVALID" in text


def test_the_filter_line_matches_what_retrieval_returned(stored):
    _, ids, ports = stored
    text = view(stored, "on-worker")
    jurisdiction, as_of = re.search(r"^filter: jurisdiction=(\S+), in force on (\S+)$", text, re.M).groups()
    listed = re.findall(r"^    (\S+) (?:pinned|score=)", block(text, "retrieved:"), re.M)
    assert listed
    from datetime import date
    day = date.fromisoformat(as_of)
    for section_id in listed:
        ref = ports.lookup(section_id)
        assert ref.jurisdiction == jurisdiction
        assert ref.in_force_from <= day and (ref.in_force_to is None or day < ref.in_force_to)


def test_an_unknown_trace_id_exits_2_without_a_traceback(capsys):
    code = main(["trace", "00000000-0000-0000-0000-000000000000", "--fixtures", str(ROOT / "data" / "corpus"),
                 "--seed", str(ROOT / "data" / "seed")])
    err = capsys.readouterr().err
    assert code == 2 and "error: no stored trace 00000000-0000-0000-0000-000000000000" in err
    assert "Traceback" not in err


def test_the_page_trace_link_serves_the_same_inspection():
    from fastapi.testclient import TestClient
    from jurisengine.web.app import create_app
    client = TestClient(create_app("memory", ROOT / "data" / "corpus", ROOT / "data" / "seed",
                                   ROOT / "data" / "demo" / "employees.json"))
    body = client.post("/api/answer", json={"question": "How much overtime is this employee owed this week?",
                                            "record_id": "on-worker"}).json()
    shown = client.get(f"/api/trace/{body['trace_id']}").json()["inspection"]
    assert all(h in shown for h in HEADINGS) and "outcome: answer" in shown


@pytest.mark.db
def test_postgres_trace_view_reads_answer_trace(conn, capsys):
    from jurisengine.demo.flow import run_flow
    from jurisengine.load import load_all
    from jurisengine.service.pg_ports import PgPorts

    load_all(conn, sorted((ROOT / "data" / "corpus").glob("*.txt")), ROOT / "data" / "seed")
    ports = PgPorts(conn, "en")
    assert run_flow(ports, ports.trace_store(), ROOT / "data" / "demo" / "synthetic_events.csv", None) == 0
    first = re.search(r"^  trace: (\S+)$", capsys.readouterr().out, re.M).group(1)
    request, outcome = ports.trace_store().get(first)
    text = format_inspection(request, outcome)
    assert "jurisdiction: CA-ON" in text and "outcome: answer" in text
    assert re.search(r"on-esa-2000:s22\(1\) : ok$", text, re.M)


def test_the_filter_line_is_only_what_retrieval_applies_and_the_window_is_a_separate_gate(stored):
    text = view(stored, "on-worker")
    assert re.search(r"^filter: jurisdiction=CA-ON, in force on 2026-11-12$", text, re.M)
    assert re.search(r"^window: as-of 2026-11-12 inside a consolidation window \(2026-01-01/2026-11-12\); "
                     r"checked before retrieval, 5\.8$", text, re.M)


def test_rules_and_scope_sections_are_printed_as_unpaired_lists(stored):
    text = view(stored, "on-worker")
    assert "    scope rules considered: work_location" in text
    assert "    scope sections tested (not paired with the rules): ESA 2000, s. 3(1)" in text


def test_retrieved_sections_are_in_force_on_the_as_of_date(stored):
    from datetime import date
    _, _, ports = stored
    listed = re.findall(r"^    (\S+) (?:pinned|score=)", block(view(stored, "on-worker"), "retrieved:"), re.M)
    as_of = date(2026, 11, 12)
    for section_id in listed:
        ref = ports.lookup(section_id)
        assert ref.in_force_from <= as_of and (ref.in_force_to is None or as_of < ref.in_force_to)


def synthetic(trace, status="refusal", reason="CITATION_INVALID", text="refused"):
    from datetime import date
    from jurisengine.service.pipeline import Outcome
    request = Request("q", None, None, "CA-ON", date(2026, 11, 12))
    return format_inspection(request, Outcome(status, "CA-ON", text, [], [], reason, trace))


def test_answer_wide_problems_and_a_twice_cited_section_and_a_scored_pin():
    text = synthetic([
        {"step": "resolve", "jurisdiction": "CA-ON", "considered": [], "clarify": [], "scope": []},
        {"step": "retrieve", "pinned": ["a:s1"], "hits": [{"section_id": "a:s1", "score": 2.5}]},
        {"step": "generate", "generator": "g", "cited": ["a:s1", "a:s1"]},
        {"step": "validate", "problems": [["a:s1", "unquoted_citation"], ["", "ungrounded_number:9"]]},
    ])
    assert "    a:s1 pinned score=2.5" in text
    assert text.count("    a:s1 : unquoted_citation") == 2
    assert "    (whole answer) : ungrounded_number:9" in text


def test_a_refusal_after_retrieval_with_no_hits():
    text = synthetic([
        {"step": "resolve", "jurisdiction": "CA-ON", "considered": [], "clarify": [], "scope": []},
        {"step": "retrieve", "pinned": [], "hits": []},
        {"step": "refuse", "reason_code": "NO_SUPPORT"},
    ], reason="NO_SUPPORT", text="no support")
    assert "retrieved: none" in text and "citations: none (refused before generation)" in text
    assert "outcome: refusal NO_SUPPORT" in text


@pytest.mark.parametrize("sid, expected", [
    ("remote-worker", ("jurisdiction: unresolved", "outcome: refusal JURISDICTION_UNRESOLVED")),
    ("on-supervisor", ("outcome: refusal NOT_APPLICABLE", "exemption: O. Reg. 285/01, s. 8(b)")),
    ("quebec-worker", ("retrieved: none",)),
])
def test_other_refusal_paths(stored_all, sid, expected):
    store, ids = stored_all
    request, outcome = store.get(ids[sid])
    text = format_inspection(request, outcome)
    assert all(e in text for e in expected)


@pytest.fixture(scope="module")
def stored_all():
    scenes = load_scenes(ROOT / "data" / "demo" / "scenes.json")
    store, ids = MemoryTraceStore(), {}
    with open_ports("memory", ROOT / "data" / "corpus", ROOT / "data" / "seed", "en") as ports:
        for s in scenes:
            request = Request(s.question, s.person, s.employer, s.jurisdiction, s.as_of)
            ids[s.id] = store.put(request, answer(request, ports, load_locale("en"), generator_named(s.generator)))
    return store, ids


def test_the_memory_adapter_says_it_keeps_no_traces(capsys):
    main(["trace", "00000000-0000-0000-0000-000000000000", "--fixtures", str(ROOT / "data" / "corpus"),
          "--seed", str(ROOT / "data" / "seed")])
    assert "the memory adapter keeps no stored traces; use --adapter postgres" in capsys.readouterr().err


def test_a_malformed_id_is_refused_before_the_store(capsys):
    code = main(["trace", "not-a-uuid", "--fixtures", str(ROOT / "data" / "corpus"), "--seed", str(ROOT / "data" / "seed")])
    assert code == 2 and "error: not a trace id: not-a-uuid" in capsys.readouterr().err


def test_the_page_inspection_equals_the_cli_view():
    from fastapi.testclient import TestClient
    from jurisengine.service.trace_store import outcome_from, request_from
    from jurisengine.web.app import create_app
    client = TestClient(create_app("memory", ROOT / "data" / "corpus", ROOT / "data" / "seed",
                                   ROOT / "data" / "demo" / "employees.json"))
    body = client.post("/api/answer", json={"question": "How much overtime is this employee owed this week?",
                                            "record_id": "on-worker"}).json()
    shown = client.get(f"/api/trace/{body['trace_id']}").json()
    assert shown["inspection"] == format_inspection(request_from(shown["request"]), outcome_from(shown["outcome"]))


def test_a_date_outside_the_window_says_outside(stored):
    """The window step is recorded before the gate is checked (pipeline._outside_window)."""
    from datetime import date
    _, _, ports = stored
    request = Request("After how many hours in a work week does overtime pay start?", None, None, "CA-ON", date(2020, 1, 1))
    text = format_inspection(request, answer(request, ports, load_locale("en")))
    assert "outcome: refusal OUTSIDE_CONSOLIDATION" in text
    assert re.search(r"^window: as-of 2020-01-01 outside every consolidation window \(2026-01-01/2026-11-12\); "
                     r"refused before retrieval, 5\.8$", text, re.M)
    assert " inside " not in text


@pytest.mark.parametrize("bad", ["urn:uuid:00000000-0000-0000-0000-000000000000", "{00000000-0000-0000-0000-000000000000}"])
def test_only_the_canonical_uuid_form_is_accepted(capsys, bad):
    code = main(["trace", bad, "--fixtures", str(ROOT / "data" / "corpus"), "--seed", str(ROOT / "data" / "seed")])
    assert code == 2 and f"error: not a trace id: {bad}" in capsys.readouterr().err


@pytest.mark.parametrize("bad", ["not-a-uuid", "urn:uuid:00000000-0000-0000-0000-000000000000"])
def test_the_page_trace_route_refuses_a_malformed_id(bad):
    from fastapi.testclient import TestClient
    from jurisengine.web.app import create_app
    client = TestClient(create_app("memory", ROOT / "data" / "corpus", ROOT / "data" / "seed",
                                   ROOT / "data" / "demo" / "employees.json"))
    assert client.get(f"/api/trace/{bad}").status_code == 422
