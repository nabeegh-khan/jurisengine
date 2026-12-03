"""The core demo flow (DESIGN 5.9): beats 0 to 3 through the service pipeline, printed as they
run, then checked for every line the demo depends on. Exit status 1 when one is missing."""
import re
from datetime import date
from pathlib import Path

from ..reference import JURISDICTIONS
from ..service.cli import DEFAULT_SCENES
from ..service.demo import Scene, check_scene, load_scenes
from ..service.generators import generator_named
from ..service.locale import load_locale
from ..service.pipeline import Outcome, Request, answer
from ..service.trace_print import format_outcome
from .beat0 import format_beat0, resolve_all
from .cited import cited_texts
from .events import read_events
from .overtime import computed_line
from .replay import compare, format_timing

DAYS = (8, 8, 8, 8, 8, 6)  # the week narrated in beat 1 (BUILD.md 17:54): five 8-hour days, a 6-hour Saturday
HOURS = sum(DAYS)  # 46, the hours in beat 1's question (BUILD.md 17:35)
DAY_PATTERN = (f"  hours this week: {' + '.join(map(str, DAYS))} = {HOURS} "
               "(five 8-hour days and a 6-hour Saturday)")
BEAT1 = ("on-worker", "bc-worker")
BEAT2 = ("quebec-worker", "on-supervisor")
BEAT2_CODES = ("NOT_COVERED", "NOT_APPLICABLE")  # the refusal codes beat 2's scenes expect
NAMES = {j["code"]: j["name"] for j in JURISDICTIONS}
TIMING_LINES = len(BEAT1) + len(BEAT2) + 1  # one per question asked, plus the replay

CHECKS = (
    ("beat 0 counts", r"^  (CA[-A-Z]*( \(federal\))?|JURISDICTION_UNRESOLVED): \d+"),
    ("beat 0 resolve time", r"^  resolve time per record: mean="),
    ("beat 1 where CA-ON", r"^  where: CA-ON .* as of \d{4}-\d{2}-\d{2}$"),
    ("beat 1 where CA-BC", r"^  where: CA-BC .* as of \d{4}-\d{2}-\d{2}$"),
    ("beat 1 citation CA-ON", r"^  cite: .*\[on-esa-2000:s22\(1\)\]$"),
    ("beat 1 citation CA-BC", r"^  cite: .*\[bc-esa-1996:s35\(1\)\]$"),
    ("beat 1 day pattern", "^" + re.escape(DAY_PATTERN) + "$"),
    ("beat 1 computed CA-ON", rf"^  computed \(not part of the validated answer\): {HOURS} - 44 = 2 hours owed"),
    ("beat 1 computed CA-BC", rf"^  computed \(not part of the validated answer\): {HOURS} - 40 = 6 hours owed"),
    *((f"beat 2 refusal code {code}", rf"^  refusal code: {code}$") for code in BEAT2_CODES),
    ("beat 2 exemption", r"^  exemption: O\. Reg\. 285/01, s\. 8\(b\) <https://\S+>$"),  # B3, 5.7
    ("beat 3 replay MATCH", r"^  replay [0-9a-f-]{36}: MATCH$"),
)


def missing_lines(out: str) -> list[str]:
    """Each required line absent from the printout, by name (the demo's own check and the test's)."""
    missing = [name for name, pattern in CHECKS if not re.search(pattern, out, re.M)]
    found = len(re.findall(r"^  timing: ", out, re.M))
    if found != TIMING_LINES:
        missing.append(f"timing lines ({TIMING_LINES} needed, {found} found)")
    return missing


def run_flow(ports, store, events: Path, columns: Path | None, scenes: Path = DEFAULT_SCENES) -> int:
    printed: list[str] = []

    def emit(text: str) -> None:
        print(text)
        printed.append(text)

    locale = load_locale("en")
    by_id = {s.id: s for s in load_scenes(scenes)}
    absent = [s for s in BEAT1 + BEAT2 if s not in by_id]
    if absent:
        raise ValueError(f"scenes file: missing scene(s) {', '.join(absent)}")
    as_of = by_id[BEAT1[0]].as_of
    failures = _beat0(ports, events, columns, as_of, emit)
    emit(f"=== beat 1: the same question, {HOURS} hours this week, two workers in two provinces")
    traces = {}
    for scene_id in BEAT1:
        outcome, traces[scene_id] = _ask(by_id[scene_id], ports, store, locale, emit)
        emit(DAY_PATTERN)
        emit(computed_line(HOURS, cited_texts(ports, by_id[scene_id].question, by_id[scene_id].as_of, outcome)))
        failures += check_scene(by_id[scene_id], outcome, ports.lookup)
    emit("=== beat 2: questions it must refuse, each with its code")
    for scene_id in BEAT2:
        outcome, _ = _ask(by_id[scene_id], ports, store, locale, emit)
        failures += check_scene(by_id[scene_id], outcome, ports.lookup)
    emit(f"=== beat 3: replay beat 1's {BEAT1[0]} answer from its stored trace")
    failures += _replay(traces[BEAT1[0]], ports, store, locale, emit)
    failures += missing_lines("\n".join(printed))
    emit("demo: every beat shown" if not failures else f"demo: FAILED: {'; '.join(failures)}")
    return 1 if failures else 0


def _beat0(ports, events: Path, columns: Path | None, as_of: date, emit) -> list[str]:
    workers = read_events(events, columns)
    results = resolve_all(workers, as_of)
    resolved = {r.jurisdiction for r in results if r.jurisdiction}
    covered = {j for j in resolved if any(i.ingest_status == "ingested" for i in ports.instruments(j))}
    rows = sum(len(f.employments) for f in workers.values())
    emit(format_beat0(results, covered, rows, as_of))
    return []


def _ask(scene: Scene, ports, store, locale, emit) -> tuple[Outcome, str]:
    request = Request(scene.question, scene.person, scene.employer, scene.jurisdiction, scene.as_of)
    outcome = answer(request, ports, locale, generator_named(scene.generator))
    trace_id = store.put(request, outcome)
    emit(f"--- {scene.title}")
    emit(f"  question: {scene.question}")
    emit(f"  trace: {trace_id}")
    if outcome.status == "answer":
        cites = "; ".join(c["citation"] for c in outcome.citations)
        emit(f"  where: {outcome.jurisdiction} {NAMES.get(outcome.jurisdiction, '')} | statute and section: "
             f"{cites} | as of {scene.as_of.isoformat()}")
    else:
        emit(f"  refusal code: {outcome.reason_code}")
    emit(format_outcome(outcome))
    emit(format_timing(outcome.timings))
    return outcome, trace_id


def _replay(trace_id: str, ports, store, locale, emit) -> list[str]:
    request, stored = store.get(trace_id)
    replayed = answer(request, ports, locale, generator_named(_generator_of(stored)))
    differs = compare(stored, replayed)
    emit(f"  stored request: {request.question} (person {request.person_id}, employer "
         f"{request.employer_id}, as of {request.as_of.isoformat()})")
    emit(f"  replay {trace_id}: MATCH" if differs is None else f"  replay {trace_id}: DIFFERS in {differs}")
    emit(format_timing(replayed.timings))
    return [] if differs is None else [f"replay differs in {differs}"]


def _generator_of(outcome: Outcome) -> str:
    """The stored trace names the generator function (DESIGN 5.2); map it back to its registry name."""
    from ..service.generators import GENERATORS

    used = next((s["generator"] for s in outcome.trace if s.get("step") == "generate"), None)
    return next((name for name, fn in GENERATORS.items() if fn.__name__ == used), "extractive")
