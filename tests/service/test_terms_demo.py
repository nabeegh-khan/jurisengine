"""Demo scene fr-federal-worker (DESIGN 5.13): it passes, prints the term line, and its stored
trace replays to MATCH; the inspection view of the stored trace prints the term line too."""
from pathlib import Path

from jurisengine.demo.replay import compare
from jurisengine.service.adapters import open_ports
from jurisengine.service.cli import main
from jurisengine.service.demo import load_scenes
from jurisengine.service.generators import generator_named
from jurisengine.service.inspect import format_inspection
from jurisengine.service.locale import load_locale
from jurisengine.service.pipeline import Request, answer
from jurisengine.service.trace_store import MemoryTraceStore

ROOT = Path(__file__).resolve().parents[2]
TERM_LINE = 'term: "heures supplémentaires" = "overtime" (CLC, s. 166) -> topic overtime_weekly'


def scene():
    return {s.id: s for s in load_scenes(ROOT / "data" / "demo" / "scenes.json")}["fr-federal-worker"]


def test_the_scene_is_the_federal_worker_asking_in_french():
    s = scene()
    assert (s.person, s.employer, s.jurisdiction) == ("p-chen", "e-bank", None)
    assert s.question == "J'ai travaillé 46 heures cette semaine. Ai-je droit à des heures supplémentaires ?"
    assert s.expect == {"status": "answer", "jurisdiction": "CA", "reason_code": None}


def test_cli_demo_passes_the_scene_and_prints_the_term_line(capsys):
    code = main(["demo", "--fixtures", str(ROOT / "data" / "corpus"), "--seed", str(ROOT / "data" / "seed")])
    out = capsys.readouterr().out
    assert code == 0
    assert "PASS scene fr-federal-worker" in out.splitlines()
    assert f"  {TERM_LINE}" in out.splitlines()
    block = out.split("=== fr-federal-worker")[1].split("PASS scene fr-federal-worker")[0]
    assert "  cite: CLC, s. 169(1) [ca-clc-1985:s169(1)]" in block
    assert "  cite: CLC, s. 174(1) [ca-clc-1985:s174(1)]" in block


def test_the_stored_trace_replays_to_match_and_its_inspection_prints_the_term_line():
    s = scene()
    locale = load_locale("en")
    store = MemoryTraceStore()
    with open_ports("memory", ROOT / "data" / "corpus", ROOT / "data" / "seed", "en") as ports:
        request = Request(s.question, s.person, s.employer, s.jurisdiction, s.as_of)
        trace_id = store.put(request, answer(request, ports, locale, generator_named(s.generator)))
        stored_request, stored = store.get(trace_id)
        replayed = answer(stored_request, ports, locale, generator_named(s.generator))
    assert compare(stored, replayed) is None
    assert TERM_LINE in format_inspection(stored_request, stored).splitlines()
