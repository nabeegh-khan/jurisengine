"""The core demo flow end to end (DESIGN 5.9, BUILD.md 17:35): one command runs beats 0 to 3;
the run fails if any beat's citation, refusal code, computed line, replay or timing line is missing."""
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

from jurisengine.demo.__main__ import main
from jurisengine.demo.flow import missing_lines

ROOT = Path(__file__).resolve().parents[2]
ARGS = ["--fixtures", str(ROOT / "data" / "corpus"), "--seed", str(ROOT / "data" / "seed")]


def required(out: str) -> None:
    """Every line the demo depends on, checked by the test itself, not only by the command."""
    assert "=== beat 0:" in out
    assert re.search(r"^  CA-ON: \d+ \(answerable\)$", out, re.M)
    assert re.search(r"^  resolve time per record: mean=", out, re.M)
    assert "=== beat 1:" in out
    assert re.search(r"^  cite: .*\[on-esa-2000:s22\(1\)\]$", out, re.M)
    assert re.search(r"^  cite: .*\[bc-esa-1996:s35\(1\)\]$", out, re.M)
    assert "46 - 44 = 2 hours owed at the overtime rate" in out
    assert "46 - 40 = 6 hours owed at the overtime rate" in out
    assert re.search(r"^  where: CA-ON .* as of 2026-11-12$", out, re.M)
    assert re.search(r"^  where: CA-BC .* as of 2026-11-12$", out, re.M)
    assert "=== beat 2:" in out
    assert re.search(r"^  refusal code: NOT_COVERED$", out, re.M)
    assert "=== beat 3:" in out
    assert re.search(r"^  replay [0-9a-f-]{36}: MATCH$", out, re.M)
    timings = re.findall(r"^  timing: resolve=\S+ retrieve=\S+ validate=\S+ total=\S+ ms$", out, re.M)
    assert len(timings) == 5  # ON, BC, Quebec, the Ontario supervisor, the replay
    answered = r"^  timing: resolve=[\d.]+ retrieve=[\d.]+ validate=[\d.]+ total=[\d.]+ ms$"
    assert len(re.findall(answered, out, re.M)) == 3  # ON, BC and the replay reach every step


def test_the_computed_number_never_enters_the_stored_answer(capsys):
    """Review #38 B6: the hours owed are printed beside the answer, never inside its validated text."""
    from jurisengine.demo.flow import run_flow
    from jurisengine.service.memory_ports import MemoryPorts
    from jurisengine.service.trace_store import MemoryTraceStore

    ports = MemoryPorts.from_files(sorted((ROOT / "data" / "corpus").glob("*.txt")), ROOT / "data" / "seed", "en")
    store = MemoryTraceStore()
    assert run_flow(ports, store, ROOT / "data" / "demo" / "synthetic_events.csv", None) == 0
    ids = re.findall(r"^  trace: (\S+)$", capsys.readouterr().out, re.M)
    texts = [store.get(i)[1].text for i in ids]
    assert len(texts) == 4 and not any("hours owed" in t or "46 - " in t for t in texts)


def test_the_cited_text_lookup_follows_the_fallback_topic_in_the_trace():
    from types import SimpleNamespace

    from jurisengine.demo.cited import cited_texts
    from jurisengine.service.generator import Retrieved
    from jurisengine.service.pipeline import Outcome

    asked = []
    ports = SimpleNamespace(
        cell_sections=lambda topic, j, d: asked.append(topic) or [Retrieved("s1", "S, s. 1", "40 hours a week", 1.0)],
        retrieve=lambda q, j, d: [])
    scene = SimpleNamespace(question="q", as_of=None)
    out = Outcome("answer", "CA-BC", "t", [{"section_id": "s1", "citation": "S, s. 1"}], [], None,
                  [{"step": "topic", "topic": "overtime_daily", "fallback": "overtime_weekly"}])
    assert cited_texts(ports, scene.question, scene.as_of, out) == [("S, s. 1", "40 hours a week")]
    assert asked == ["overtime_weekly"]


def test_the_demo_runs_all_four_beats_on_the_memory_adapter(capsys):
    code = main(ARGS)
    out = capsys.readouterr().out
    assert code == 0, out
    required(out)
    assert missing_lines(out) == []


def test_the_check_names_each_missing_line():
    assert missing_lines("") == ["beat 0 counts", "beat 0 resolve time", "beat 1 where CA-ON",
                                 "beat 1 where CA-BC", "beat 1 citation CA-ON", "beat 1 citation CA-BC",
                                 "beat 1 day pattern", "beat 1 computed CA-ON", "beat 1 computed CA-BC",
                                 "beat 2 refusal code NOT_COVERED", "beat 2 refusal code NOT_APPLICABLE",
                                 "beat 2 exemption", "beat 3 replay MATCH", "timing lines (5 needed, 0 found)"]


def test_a_refusal_with_another_code_fails_the_check(capsys):
    main(ARGS)
    out = capsys.readouterr().out.replace("  refusal code: NOT_COVERED", "  refusal code: NO_SUPPORT")
    assert missing_lines(out) == ["beat 2 refusal code NOT_COVERED"]


def test_the_bc_day_pattern_is_printed_with_the_bc_answer(capsys):
    main(ARGS)
    out = capsys.readouterr().out
    bc = out[out.index("  where: CA-BC"):out.index("=== beat 2")]
    assert "  hours this week: 8 + 8 + 8 + 8 + 8 + 6 = 46 (five 8-hour days and a 6-hour Saturday)" in bc


def test_a_printout_without_one_timing_line_fails_the_check(capsys):
    main(ARGS)
    out = capsys.readouterr().out
    first = re.search(r"^  timing: .*\n", out, re.M)
    assert missing_lines(out[:first.start()] + out[first.end():]) == ["timing lines (5 needed, 4 found)"]


@pytest.mark.parametrize("bad", ["directory", "missing", "bad_codes", "bad_columns"])
def test_a_bad_input_file_gives_error_and_exit_2_not_a_traceback(tmp_path, capsys, bad):
    events, extra = tmp_path, []
    if bad == "missing":
        events = tmp_path / "nope.csv"
    elif bad == "bad_codes":
        events = tmp_path / "e.csv"
        events.write_text("event_id,worker_id,employer_id,location_id,location_jurisdiction,kind,federal_work,"
                          "hired_in,effective_from,effective_to\nx1,w,e,l,ON,hire,false,,2025-01-01,\n",
                          encoding="utf-8")
    elif bad == "bad_columns":
        columns = tmp_path / "c.json"
        columns.write_text("[1]", encoding="utf-8")
        events, extra = ROOT / "data" / "demo" / "synthetic_events.csv", ["--columns", str(columns)]
    code = main([*ARGS, "--events", str(events), *extra])
    err = capsys.readouterr().err
    assert code == 2
    assert err.startswith("error: ") and "Traceback" not in err


def test_a_scenes_file_without_a_beat_scene_is_a_clear_input_error(tmp_path):
    import json

    from jurisengine.demo.flow import run_flow
    from jurisengine.service.cli import DEFAULT_SCENES
    from jurisengine.service.memory_ports import MemoryPorts
    from jurisengine.service.trace_store import MemoryTraceStore

    scenes = [s for s in json.loads(DEFAULT_SCENES.read_text(encoding="utf-8")) if s["id"] != "bc-worker"]
    path = tmp_path / "scenes.json"
    path.write_text(json.dumps(scenes), encoding="utf-8")
    ports = MemoryPorts.from_files(sorted((ROOT / "data" / "corpus").glob("*.txt")), ROOT / "data" / "seed", "en")
    with pytest.raises(ValueError, match="missing scene.*bc-worker"):
        run_flow(ports, MemoryTraceStore(), ROOT / "data" / "demo" / "synthetic_events.csv", None, path)


def test_the_demo_expects_one_timing_line_per_question_plus_the_replay():
    from jurisengine.demo import flow
    assert flow.TIMING_LINES == 5  # ON, BC, Quebec, supervisor, the replay; changes only when a scene is added


def test_one_command_runs_it():
    env = {**os.environ, "PYTHONIOENCODING": "utf-8"}
    run = subprocess.run([sys.executable, "-m", "jurisengine.demo", *ARGS], capture_output=True, text=True,
                         encoding="utf-8", env=env, timeout=300)
    assert run.returncode == 0, run.stderr
    required(run.stdout)


@pytest.mark.db
def test_the_demo_runs_against_postgres_and_replays_from_the_table(conn, capsys):
    from jurisengine.demo.flow import run_flow
    from jurisengine.load import load_all
    from jurisengine.service.pg_ports import PgPorts
    from jurisengine.service.trace_store import PgTraceStore

    load_all(conn, sorted((ROOT / "data" / "corpus").glob("*.txt")), ROOT / "data" / "seed")
    store = PgTraceStore(conn)
    code = run_flow(PgPorts(conn, "en"), store, ROOT / "data" / "demo" / "synthetic_events.csv", None)
    out = capsys.readouterr().out
    assert code == 0, out
    required(out)
    stored = conn.execute("SELECT count(*) FROM answer_trace").fetchone()[0]
    assert stored == 4  # ON, BC, Quebec, supervisor; the replay reads, it does not store


@pytest.mark.db
@pytest.mark.parametrize("statement", ["UPDATE answer_trace SET outcome = '{\"x\": 1}'",
                                       "DELETE FROM answer_trace", "TRUNCATE answer_trace"])
def test_the_trace_table_is_append_only(conn, statement):
    import psycopg

    conn.execute("INSERT INTO answer_trace (trace_id, request, outcome) VALUES "
                 "('00000000-0000-0000-0000-000000000001', '{}', '{}')")
    with pytest.raises(psycopg.errors.RaiseException, match="append-only"):
        conn.execute(statement)


def test_beat_2_refuses_the_ontario_supervisor_and_names_the_regulation(capsys):
    """DESIGN 5.9 beat 2: B3's scene, refused NOT_APPLICABLE with the excluding provision printed."""
    from jurisengine.demo.__main__ import main as demo_main
    assert demo_main(ARGS) == 0
    out = capsys.readouterr().out
    beat2 = out.split("=== beat 2")[1].split("=== beat 3")[0]
    assert re.search(r"^  refusal code: NOT_APPLICABLE$", beat2, re.M)
    assert re.search(r"^  exemption: O\. Reg\. 285/01, s\. 8\(b\) <https://www\.ontario\.ca/laws/regulation/010285>$",
                     beat2, re.M)
    assert re.search(r"^  refusal code: NOT_COVERED$", beat2, re.M)


def test_a_printout_without_the_exemption_line_fails_the_check(capsys):
    main(ARGS)
    out = capsys.readouterr().out
    line = re.search(r"^  exemption: .*\n", out, re.M)
    assert missing_lines(out[:line.start()] + out[line.end():]) == ["beat 2 exemption"]
