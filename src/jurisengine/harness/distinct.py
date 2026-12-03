"""DESIGN 6.9: distinct paired probes and a negative control.

A probe is a hand-written frame of a topic with one parameter value, a sentence naming another loaded
jurisdiction O, a confirmed cell (topic, home H) and a synthetic worker governed by H whose other facts
point at O. No two probes share question text and home. Run twice on one set: gated (the full pipeline)
and the negative control (jurisdiction filter off, citation validator off). Memory adapter, extractive
generator, no model call.

    python -m jurisengine.harness.distinct ."""
import csv
import sys
import time
from collections import Counter
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from ..service.facts import Employment, Facts, Presence, Residence
from ..service.resolver import resolve
from ..service.validator import _in_force
from .intervals import wilson
from .paired import AS_OF, LOADED, OTHER_NAMES, SUFFIX, _append, confirmed_cells
from .paired import _instrument_jurisdictions as instrument_jurisdictions

PROVINCES = ("CA-ON", "CA-BC", "CA-AB")
LOCATION = {"CA-ON": "l-tor", "CA-BC": "l-van", "CA-AB": "l-cgy"}
FROM = date(2025, 1, 1)
PATTERNS = tuple(f"{n:03b}" for n in range(8))  # residence, head office, hired in: 1 points at O's side

__all__ = ["AS_OF", "OTHER_NAMES", "instrument_jurisdictions"]


@dataclass(frozen=True)
class Frame:
    id: str
    topic: str
    text: str


@dataclass(frozen=True)
class Record:
    person_id: str
    employer_id: str
    home: str
    location: str
    federal_work: bool
    residence: str
    head_office: str
    hired_in: str


@dataclass(frozen=True)
class Probe:
    id: str
    topic: str
    home: str
    other: str
    frame_id: str
    value: str
    person_id: str
    employer_id: str
    text: str


def _rows(path: Path) -> list[dict]:
    with path.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def load_frames(root: Path) -> list[Frame]:
    return [Frame(**r) for r in _rows(Path(root) / "data" / "paired" / "frame.csv")]


def load_values(root: Path) -> dict[str, list[str]]:
    values: dict[str, list[str]] = {}
    for r in _rows(Path(root) / "data" / "paired" / "value.csv"):
        values.setdefault(r["topic"], []).append(r["value"])
    return values


def fill(frame: Frame, value: str, other: str) -> str:
    return frame.text.replace("{v}", value) + SUFFIX[other]


def _next_province(jurisdiction: str, skip: str) -> str:
    """The first province after `jurisdiction` in PROVINCES' cycle that is neither it nor `skip`."""
    start = PROVINCES.index(jurisdiction) if jurisdiction in PROVINCES else -1
    for step in range(1, len(PROVINCES) + 1):
        candidate = PROVINCES[(start + step) % len(PROVINCES)]
        if candidate not in (jurisdiction, skip):
            return candidate
    raise ValueError(f"no third province for {jurisdiction}, {skip}")


def _record(home: str, other: str, pattern: str) -> Record:
    """DESIGN 6.9 fact pattern: each bit of `pattern` points one fact at O's side (1) or H's side (0)."""
    if home == "CA":
        location, o_side, h_side = other, other, _next_province(other, other)
    else:
        o_side = other if other != "CA" else _next_province(home, home)
        location, h_side = home, home
    residence, head_office, hired_in = (o_side if bit == "1" else h_side for bit in pattern)
    slug = f"{home[3:] or 'ca'}-{other[3:] or 'ca'}-{pattern}".lower()
    return Record(f"p-dq-{slug}", f"e-dq-{slug}", home, location, home == "CA", residence, head_office, hired_in)


def facts_of(record: Record) -> Facts:
    employment = Employment(record.location, record.federal_work, record.hired_in, FROM, None)
    residences = tuple(Residence(record.residence, kind, FROM, None) for kind in ("residence", "domicile"))
    return Facts((employment,), residences, (Presence(record.head_office, "head_office", FROM, None),))


def records(root: Path):
    """(kept records by ordered pair, dropped (home, other, pattern, resolution)): DESIGN 6.9."""
    kept: dict[tuple[str, str], list[Record]] = {}
    dropped: list[tuple[str, str, str, str | None]] = []
    for home in LOADED:
        for other in (o for o in LOADED if o != home):
            for pattern in PATTERNS:
                record = _record(home, other, pattern)
                resolved = resolve(facts_of(record), AS_OF)
                if resolved.jurisdiction == home:
                    kept.setdefault((home, other), []).append(record)
                else:
                    dropped.append((home, other, pattern, resolved.jurisdiction or resolved.reason))
    return kept, dropped


def build_probes(root: Path) -> list[Probe]:
    frames: dict[str, list[Frame]] = {}
    for f in load_frames(root):
        frames.setdefault(f.topic, []).append(f)
    values = load_values(root)
    kept, _ = records(root)
    turn: Counter = Counter()
    probes = []
    for topic, home in confirmed_cells(root):
        for other in (o for o in LOADED if o != home):
            for frame in frames.get(topic, []):
                for value in values[topic]:
                    pair = kept[(home, other)]
                    record = pair[turn[(home, other)] % len(pair)]
                    turn[(home, other)] += 1
                    probes.append(Probe(f"{frame.id}|{value}|{home}|{other}", topic, home, other, frame.id, value,
                                        record.person_id, record.employer_id, fill(frame, value, other)))
    return probes


def texts_by_homes(probes: list[Probe]) -> dict[int, int]:
    """How many question texts are asked in 1, 2 or 3 homes (DESIGN 6.9: a question is its text)."""
    homes = Counter(p.text for p in probes)
    return dict(sorted(Counter(homes.values()).items()))


def paired_texts(probes: list[Probe]) -> set[str]:
    """Texts asked in two homes or more: paired, with a different correct answer in each (DESIGN 6.9)."""
    homes = Counter(p.text for p in probes)
    return {text for text, n in homes.items() if n >= 2}


def _cell_rows(root: Path) -> list[dict]:
    return _rows(Path(root) / "data" / "seed" / "topic_cell_section.csv")


def expected_sections(root: Path) -> dict[tuple[str, str], frozenset[str]]:
    """Each confirmed cell's sections, each checked in force in the loaded corpus on AS_OF (DESIGN 6.9)."""
    from ..service.adapters import open_ports
    root = Path(root)
    confirmed = set(confirmed_cells(root))
    found: dict[tuple[str, str], set[str]] = {}
    with open_ports("memory", root / "data" / "corpus", root / "data" / "seed", "en") as ports:
        for row in _cell_rows(root):
            cell = (row["topic"], row["jurisdiction"])
            if cell not in confirmed:
                continue
            ref = ports.lookup(row["section_id"])
            if ref is None or ref.jurisdiction != cell[1] or not _in_force(ref, AS_OF):
                raise ValueError(f"cell {cell}: {row['section_id']} is not in force in the loaded corpus on {AS_OF}")
            found.setdefault(cell, set()).add(row["section_id"])
    return {cell: frozenset(s) for cell, s in found.items()}


def build_seed(root: Path, workdir: Path) -> Path:
    """A copy of data/seed with every kept record added; data/seed itself is never changed."""
    import shutil
    seed = Path(workdir) / "seed"
    shutil.copytree(Path(root) / "data" / "seed", seed, dirs_exist_ok=True)
    kept, _ = records(root)
    recs = [r for pair in sorted(kept) for r in kept[pair]]
    since = FROM.isoformat()
    _append(seed / "person.csv", [[r.person_id] for r in recs])
    _append(seed / "person_residence.csv",
            [[r.person_id, r.residence, kind, since, ""] for r in recs for kind in ("residence", "domicile")])
    _append(seed / "employer.csv", [[r.employer_id] for r in recs])
    _append(seed / "employer_presence.csv", [[r.employer_id, r.head_office, "head_office", since, ""] for r in recs])
    _append(seed / "employment_event.csv",
            [[f"ev-dq{n:03d}", r.person_id, r.employer_id, LOCATION[r.location], "hire",
              str(r.federal_work).lower(), r.hired_in, since, ""] for n, r in enumerate(recs, 1)])
    return seed


def run(root: Path, workdir: Path, control: bool = False, limit: int | None = None) -> dict:
    """One row of DESIGN 6.9: gated, or the negative control (filter off, validator off)."""
    from contextlib import nullcontext

    from ..service.adapters import open_ports
    from ..service.generators import generator_named
    from ..service.locale import load_locale
    from ..service.pipeline import Request, answer
    from .controls import filter_off, validator_off

    root = Path(root)
    seed = build_seed(root, Path(workdir) / ("control" if control else "gated"))
    probes = build_probes(root)[:limit]
    owner = instrument_jurisdictions(root)
    expected = expected_sections(root)
    homes = {r.person_id: r.home for pair in records(root)[0].values() for r in pair}
    locale, generator = load_locale("en"), generator_named("extractive")
    counts: Counter = Counter()
    behaviours, mismatches, contaminated = set(), [], []
    texts_cited: set[str] = set()
    texts_contaminated: set[str] = set()
    began = time.perf_counter()
    with open_ports("memory", root / "data" / "corpus", seed, "en") as ports:
        run_ports = filter_off(ports) if control else ports
        with validator_off() if control else nullcontext():
            for probe in probes:
                outcome = answer(Request(probe.text, probe.person_id, probe.employer_id, None, AS_OF), run_ports,
                                 locale, generator)
                resolved = next(s["jurisdiction"] for s in outcome.trace if s["step"] == "resolve")
                if resolved != homes[probe.person_id]:
                    mismatches.append(probe.id)
                cited = [c["section_id"] for c in outcome.citations]
                foreign = [c for c in cited if owner.get(c.split(":")[0]) != probe.home]
                counts["served_citations"] += len(cited)
                counts["contaminating_citations"] += len(foreign)
                counts["with_citations"] += bool(cited)
                if cited:
                    texts_cited.add(probe.text)
                if foreign:
                    texts_contaminated.add(probe.text)
                counts[f"status_{outcome.status}" if outcome.status == "answer" else f"refused_{outcome.reason_code}"] += 1
                if foreign:
                    contaminated.append(probe.id)
                if outcome.status == "answer":
                    counts[_expected_share(cited, expected[(probe.topic, probe.home)])] += 1
                behaviours.add((probe.home, tuple(sorted(cited))))
    paired = paired_texts(probes)
    counts.update({"probes": len(probes), "texts": len({p.text for p in probes}),
                   "texts_with_citations": len(texts_cited), "contaminated_texts": len(texts_contaminated),
                   "paired_texts_with_citations": len(texts_cited & paired),
                   "contaminated_paired_texts": len(texts_contaminated & paired),
                   "contaminated_probes": len(contaminated),
                   "distinct_behaviours": len(behaviours)})
    return {"counts": dict(counts), "seconds": time.perf_counter() - began, "contaminated": contaminated,
            "record_resolution_mismatches": mismatches, "probe_ids": [p.id for p in probes],
            "texts_by_homes": texts_by_homes(probes)}


def _expected_share(cited: list[str], expected: frozenset[str]) -> str:
    hit = {e for e in expected if any(c == e or c.startswith(e + "(") for c in cited)}
    if hit == expected:
        return "answered_all_expected"
    return "answered_some_expected" if hit else "answered_no_expected"


def run_both(root: Path, workdir: Path, limit: int | None = None) -> dict:
    return {"gated": run(root, workdir, control=False, limit=limit),
            "control": run(root, workdir, control=True, limit=limit)}


def _row(name: str, result: dict) -> list[str]:
    c = result["counts"]
    n, k = c.get("with_citations", 0), c["contaminated_probes"]
    lo, hi = wilson(k, n) if n else (0.0, 1.0)
    bound = f"; rule of three over probes: under {3 / n:.4%}" if n and k == 0 else ""
    return [f"{name}:", _share_line("contaminated paired question texts", c["contaminated_paired_texts"],
                                    c["paired_texts_with_citations"], "paired texts"),
            _share_line("contaminated question texts", c["contaminated_texts"], c["texts_with_citations"], "texts"),
            f"  served citations {c['served_citations']}; contaminating citations {c['contaminating_citations']}",
            f"  contaminated probes {k} of {n} serving a citation ({k / n if n else 0:.4%}; "
            f"Wilson 95% {lo:.4%} to {hi:.4%}){bound}",
            "  " + "; ".join([f"answered {c.get('status_answer', 0)}"]
                             + [f"refused {key.removeprefix('refused_')} {c[key]}" for key in sorted(c)
                                if key.startswith("refused_")]),
            f"  answered citing every expected section {c.get('answered_all_expected', 0)}; "
            f"citing some {c.get('answered_some_expected', 0)}; citing none {c.get('answered_no_expected', 0)}",
            f"  distinct served-citation sets per home: {c['distinct_behaviours']}",
            f"  runtime {result['seconds']:.1f} s"]


def _share_line(label: str, k: int, n: int, over: str) -> str:
    lo, hi = wilson(k, n) if n else (0.0, 1.0)
    bound = f"; rule of three over {over}: under {3 / n:.4%}" if n and k == 0 else ""
    return f"  {label} {k} of {n} serving a citation ({k / n if n else 0:.4%}; Wilson 95% {lo:.4%} to {hi:.4%}){bound}"


def format_table(both: dict, root: Path | None = None) -> list[str]:
    gated = both["gated"]["counts"]
    homes = both["gated"]["texts_by_homes"]
    lines = [f"distinct question texts: {gated['texts']}; "
             + "asked " + ", ".join(f"in {n} home{'s' if n > 1 else ''} {homes.get(n, 0)}" for n in (3, 2, 1)),
             f"probes (text, home): {gated['probes']}"]
    if root is not None:
        _, dropped = records(root)
        lines.append("fact patterns dropped (not resolved to the home): "
                     + ", ".join(f"{h}/{o} {p} -> {r}" for h, o, p, r in dropped))
    lines += _row("gated (filter on, validator on)", both["gated"])
    lines += _row("negative control (filter off, validator off)", both["control"])
    return lines


def main(argv: list[str] | None = None) -> int:
    """`python -m jurisengine.harness.distinct ROOT [--report PATH]`: prints both rows; with --report also
    writes the committed report (runtime lines left out, LF endings), as CI's scale job does."""
    import argparse
    import tempfile
    parser = argparse.ArgumentParser(prog="python -m jurisengine.harness.distinct")
    parser.add_argument("root", nargs="?", default=".")
    parser.add_argument("--report", type=Path)
    args = parser.parse_args(argv)
    root = Path(args.root)
    with tempfile.TemporaryDirectory() as tmp:
        both = run_both(root, Path(tmp))
    lines = format_table(both, root)
    print("\n".join(lines))
    if args.report is not None:
        kept = [line for line in lines if not line.startswith("  runtime")]
        args.report.write_bytes(("\n".join(kept) + "\n").encode("utf-8"))
    return 1 if both["gated"]["counts"]["contaminating_citations"] else 0




if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
