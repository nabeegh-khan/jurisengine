"""Per-step timing on every answer and the trace store with replay (DESIGN 5.9)."""
from datetime import date

import pytest

from jurisengine.demo.replay import compare, format_timing
from jurisengine.service.memory_ports import MemoryPorts
from jurisengine.service.pipeline import Outcome, Request, answer
from jurisengine.service.trace_store import MemoryTraceStore
from test_memory_ports import FIXTURE, SEED

AS_OF = date(2026, 11, 12)


@pytest.fixture
def ports(tmp_path):
    corpus = tmp_path / "on-test.txt"
    corpus.write_text(FIXTURE, encoding="utf-8")
    seed = tmp_path / "seed"
    seed.mkdir()
    for name, body in SEED.items():
        (seed / name).write_text(body, encoding="utf-8")
    return MemoryPorts.from_files([corpus], seed, "en")


def locale():
    from jurisengine.service.locale import load_locale
    return load_locale("en")


def test_an_answer_times_every_step(ports):
    out = answer(Request("How many hours of overtime pay am I owed?", None, None, "CA-ON", AS_OF), ports, locale())
    assert out.status == "answer"
    assert set(out.timings) == {"resolve", "retrieve", "validate", "total"}
    assert all(v >= 0 for v in out.timings.values())
    assert out.timings["total"] >= out.timings["resolve"]


def test_a_refusal_before_retrieval_times_only_what_ran(ports):
    out = answer(Request("Overtime hours?", None, None, "CA-QC", AS_OF), ports, locale())
    assert out.reason_code == "NOT_COVERED"
    assert set(out.timings) == {"resolve", "total"}


def test_timings_stay_out_of_the_trace(ports):
    out = answer(Request("How many hours of overtime pay am I owed?", None, None, "CA-ON", AS_OF), ports, locale())
    assert all("ms" not in step and "timings" not in step for step in out.trace)


def test_the_timing_line_prints_a_dash_for_a_step_not_reached():
    line = format_timing({"resolve": 0.42, "total": 1.5})
    assert line == "  timing: resolve=0.42 retrieve=- validate=- total=1.50 ms"


def test_the_memory_store_returns_what_was_put():
    store = MemoryTraceStore()
    request = Request("q", "p", "e", None, AS_OF)
    outcome = Outcome("answer", "CA-ON", "text", [{"section_id": "s", "citation": "c"}], [], None,
                      [{"step": "resolve"}])
    trace_id = store.put(request, outcome)
    got_request, got_outcome = store.get(trace_id)
    assert got_request == request and got_outcome == outcome
    assert store.put(request, outcome) != trace_id  # one id per answer given


def test_replay_matches_an_identical_outcome_and_ignores_timings():
    a = Outcome("answer", "CA-ON", "text", [], [], None, [{"step": "resolve"}])
    b = Outcome("answer", "CA-ON", "text", [], [], None, [{"step": "resolve"}])
    a.timings, b.timings = {"total": 1.0}, {"total": 9.0}
    assert compare(a, b) is None


def test_replay_names_the_first_field_that_differs():
    a = Outcome("answer", "CA-ON", "text", [], [], None, [])
    b = Outcome("answer", "CA-ON", "other text", [], [], None, [])
    assert compare(a, b) == "text"


def test_replay_compares_scope_refs_clarify_and_caveats():
    a = Outcome("answer", "CA-ON", "text", [], [], None, [])
    for name, value in (("scope_refs", [{"x": 1}]), ("clarify", [{"code": "c"}]), ("caveats", ["c"])):
        b = Outcome("answer", "CA-ON", "text", [], [], None, [])
        setattr(b, name, value)
        assert compare(a, b) == name


def test_the_run_file_response_carries_no_timings(tmp_path):
    """Run files stay reproducible between runs (verifier pass 1 E1): timings are not in them."""
    from jurisengine.service.cli import response_dict
    out = Outcome("answer", "CA-ON", "text", [], [], None, [])
    out.timings = {"total": 1.0}
    assert "timings" not in response_dict(out, "q1", AS_OF)
