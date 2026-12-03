"""DESIGN 6.13: the licence refusal set. For each jurisdiction whose terms forbid storage (licence_set),
one question asked through a typed location and through a worker record, each expected to be refused
NOT_COVERED with no citation. Memory adapter, extractive generator, no model call.

    python -m jurisengine.harness.licence_refusals ."""
import sys
from dataclasses import dataclass
from pathlib import Path

from ..reference import JURISDICTIONS
from ..web.locations import jurisdiction_of
from .licence_set import licence_restricted
from .paired import AS_OF
from .refusals import _deciding_step, _seed

QUESTION = "I worked 46 hours this week. How much overtime am I owed?"
PATHS = ("typed_location", "worker_record")
NAMES = {j["code"]: j["name"] for j in JURISDICTIONS}


@dataclass(frozen=True)
class Probe:
    jurisdiction: str
    path: str
    location: str | None
    person_id: str | None
    employer_id: str | None


def build_probes(root: Path) -> list[Probe]:
    probes = []
    for j in sorted(licence_restricted(root)):
        slug = j[3:].lower()
        probes.append(Probe(j, "typed_location", NAMES[j], None, None))
        probes.append(Probe(j, "worker_record", None, f"p-rf-{slug}", f"e-rf-{slug}"))
    return probes


def _ask(probe: Probe, ports, locale, generator):
    from ..service.pipeline import Request, answer
    if probe.path == "typed_location":
        request = Request(QUESTION, None, None, jurisdiction_of(probe.location), AS_OF)
    else:
        request = Request(QUESTION, probe.person_id, probe.employer_id, None, AS_OF)
    return answer(request, ports, locale, generator)


def _failure(probe: Probe, outcome) -> str | None:
    if probe.path == "typed_location":
        mapped = jurisdiction_of(probe.location)
        if mapped != probe.jurisdiction:
            return f"maps to {mapped}"
    if outcome.status != "refusal" or outcome.reason_code != "NOT_COVERED":
        return f"got {outcome.status} {outcome.reason_code}"
    if outcome.citations:
        return f"cites {len(outcome.citations)} section(s)"
    if outcome.jurisdiction != probe.jurisdiction:
        return f"refused for {outcome.jurisdiction}"
    step = _deciding_step(outcome)
    if step != "coverage":  # NOT_COVERED from the licence gate, not the concept or foreign-law route
        return f"decided at {step}"
    return None


def run(root: Path, workdir: Path) -> dict:
    from ..service.adapters import open_ports
    from ..service.generators import generator_named
    from ..service.locale import load_locale
    root = Path(root)
    probes = build_probes(root)
    locale, generator = load_locale("en"), generator_named("extractive")
    tally = {path: [0, 0] for path in PATHS}
    failed = []
    with open_ports("memory", root / "data" / "corpus", _seed(root, workdir), "en") as ports:
        for probe in probes:
            why = _failure(probe, _ask(probe, ports, locale, generator))
            tally[probe.path][0] += 1
            if why is None:
                tally[probe.path][1] += 1
            else:
                failed.append(f"{probe.jurisdiction} {probe.path}: {why}")
    rows = {path: tuple(tally[path]) for path in PATHS}
    rows["total"] = (sum(n for n, _ in rows.values()), sum(k for _, k in rows.values()))
    return {"jurisdictions": sorted(licence_restricted(root)), "rows": rows, "failed": failed}


def format_report(result: dict) -> list[str]:
    n, k = result["rows"]["total"]
    lines = [f"licence refusal set (DESIGN 6.13): n {n}; refused NOT_COVERED with no citation {k}",
             f"  jurisdictions ({len(result['jurisdictions'])}): {', '.join(result['jurisdictions'])}",
             f"  question: {QUESTION}"]
    for path in PATHS:
        n, k = result["rows"][path]
        lines.append(f"  {path}: n {n}; refused NOT_COVERED with no citation {k}")
    lines.append(f"failed probes: {len(result['failed'])}")
    lines += [f"  {line}" for line in result["failed"]]
    return lines


def main(argv: list[str] | None = None) -> int:
    import tempfile
    root = Path(argv[0]) if argv else Path.cwd()
    with tempfile.TemporaryDirectory() as tmp:
        result = run(root, Path(tmp))
    print("\n".join(format_report(result)))
    return 1 if result["failed"] else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
