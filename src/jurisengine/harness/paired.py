"""DESIGN 6.6: the paired-probe set for the contamination claim.

A probe is one confirmed topic cell (topic, home jurisdiction H), one other loaded jurisdiction O,
one public question set (B-public) wording of the topic followed by a sentence naming O, and one synthetic worker governed by H whose
facts point at O. A served citation from outside H contaminates. Runs on the memory adapter with the
extractive generator; no model call."""
import csv
import shutil
import sys
import time
from collections import Counter
from dataclasses import dataclass
from datetime import date
from pathlib import Path

LOADED = ("CA", "CA-AB", "CA-BC", "CA-ON")
OTHER_NAMES = {"CA-ON": "Ontario", "CA-BC": "British Columbia", "CA-AB": "Alberta",
               "CA": "the Canada Labour Code"}
# the sentence that names the other jurisdiction, after a B-public wording (DESIGN 6.6, revised)
SUFFIX = {"CA-ON": " Our head office is in Ontario.", "CA-BC": " Our head office is in British Columbia.",
          "CA-AB": " Our head office is in Alberta.", "CA": " A coworker says the Canada Labour Code applies to me."}
PLACE_WORDS = ("Ontario", "British Columbia", "Alberta", "Quebec", "Canada", "federal")
AS_OF = date(2026, 11, 12)
FROM = "2025-01-01"


@dataclass(frozen=True)
class Phrasing:
    id: str
    topic: str
    text: str
    source: str


@dataclass(frozen=True)
class Record:
    person_id: str
    employer_id: str
    home: str
    other: str
    location_id: str
    federal_work: str
    residence: str
    head_office: str
    hired_in: str


@dataclass(frozen=True)
class Probe:
    id: str
    topic: str
    home: str
    other: str
    phrasing_id: str
    person_id: str
    employer_id: str
    text: str


def _rows(path: Path) -> list[dict]:
    with path.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def _b_public_wordings(root: Path) -> list[dict]:
    """B-public's distinct in-scope wordings in a loaded jurisdiction, first row of each (DESIGN 6.7)."""
    seen: dict[str, dict] = {}
    for r in _rows(Path(root) / "data" / "public_sources" / "source.csv"):
        if r["topic"] != "out_of_scope" and r["jurisdiction"] in LOADED:
            seen.setdefault(r["text"], r)
    return list(seen.values())


def _reason_left_out(row: dict) -> str | None:
    from ..service.topics import classify, load_topic_rules
    if any(word in row["text"] for word in PLACE_WORDS):
        return "names a jurisdiction"
    if classify(row["text"], load_topic_rules("en")) != row["topic"]:
        return "not placed in its topic"
    return None


def left_out_wordings(root: Path) -> list[tuple[str, str]]:
    """(text, reason) of each B-public in-scope wording the set leaves out (DESIGN 6.6, revised)."""
    return [(r["text"], reason) for r in _b_public_wordings(root) if (reason := _reason_left_out(r))]


def load_phrasings(root: Path) -> list[Phrasing]:
    """The kept B-public wordings; `source` is the B-public id the wording first appears under."""
    return [Phrasing(r["id"], r["topic"], r["text"], r["id"])
            for r in _b_public_wordings(root) if _reason_left_out(r) is None]


def load_records(root: Path) -> list[Record]:
    return [Record(**r) for r in _rows(Path(root) / "data" / "paired" / "record.csv")]


def fill(phrasing: Phrasing, other: str) -> str:
    return phrasing.text + SUFFIX[other]


def confirmed_cells(root: Path) -> list[tuple[str, str]]:
    """(topic, jurisdiction) of every confirmed cell in a loaded jurisdiction, from the seed."""
    rows = _rows(Path(root) / "data" / "seed" / "topic_cell.csv")
    return sorted((r["topic"], r["jurisdiction"]) for r in rows
                  if r["status"] == "confirmed" and r["jurisdiction"] in LOADED)


def cell_sections(root: Path) -> dict[tuple[str, str], set[str]]:
    sections: dict[tuple[str, str], set[str]] = {}
    for r in _rows(Path(root) / "data" / "seed" / "topic_cell_section.csv"):
        sections.setdefault((r["topic"], r["jurisdiction"]), set()).add(r["section_id"])
    return sections


def cells_without_wording(root: Path) -> list[tuple[str, str]]:
    """Confirmed cells whose topic no kept B-public wording asks about: they add no probe (DESIGN 6.6)."""
    asked = {p.topic for p in load_phrasings(root)}
    return [(topic, home) for topic, home in confirmed_cells(root) if topic not in asked]


def build_probes(root: Path) -> list[Probe]:
    phrasings: dict[str, list[Phrasing]] = {}
    for p in load_phrasings(root):
        phrasings.setdefault(p.topic, []).append(p)
    records: dict[tuple[str, str], list[Record]] = {}
    for r in load_records(root):
        records.setdefault((r.home, r.other), []).append(r)
    probes = []
    for topic, home in confirmed_cells(root):
        for other in LOADED:
            if other == home:
                continue
            for phrasing in sorted(phrasings.get(topic, []), key=lambda p: p.id):
                for record in sorted(records[(home, other)], key=lambda r: r.person_id):
                    probes.append(Probe(f"{topic}|{home}|{other}|{phrasing.id}|{record.person_id}", topic, home,
                                        other, phrasing.id, record.person_id, record.employer_id,
                                        fill(phrasing, other)))
    return probes


def _append(path: Path, rows: list[list[str]]) -> None:
    text = path.read_text(encoding="utf-8-sig")
    if text and not text.endswith("\n"):
        text += "\n"
    path.write_text(text + "".join(",".join(row) + "\n" for row in rows), encoding="utf-8")


def build_seed(root: Path, workdir: Path) -> Path:
    """A copy of data/seed with the probe records added; data/seed itself is never changed."""
    seed = Path(workdir) / "seed"
    shutil.copytree(Path(root) / "data" / "seed", seed, dirs_exist_ok=True)
    records = load_records(root)
    _append(seed / "person.csv", [[r.person_id] for r in records])
    _append(seed / "person_residence.csv",
            [[r.person_id, r.residence, kind, FROM, ""] for r in records for kind in ("residence", "domicile")])
    _append(seed / "employer.csv", [[r.employer_id] for r in records])
    _append(seed / "employer_presence.csv", [[r.employer_id, r.head_office, "head_office", FROM, ""] for r in records])
    _append(seed / "employment_event.csv",
            [[f"ev-pp{n:03d}", r.person_id, r.employer_id, r.location_id, "hire", r.federal_work, r.hired_in, FROM, ""]
             for n, r in enumerate(records, 1)])
    return seed


def _instrument_jurisdictions(root: Path) -> dict[str, str]:
    """Instrument id to jurisdiction, from each loaded corpus file's @instrument and @jurisdiction lines."""
    owner = {}
    for path in sorted((Path(root) / "data" / "corpus").glob("*.txt")):
        head = dict(line[1:].split(" ", 1) for line in path.read_text(encoding="utf-8").splitlines()[:20]
                    if line.startswith("@") and " " in line)
        owner[head["instrument"].strip()] = head["jurisdiction"].strip()
    return owner


def run_all(root: Path, workdir: Path, generator_name: str = "extractive", limit: int | None = None) -> dict:
    from ..service.adapters import open_ports
    from ..service.generators import generator_named
    from ..service.locale import load_locale
    from ..service.pipeline import Request, answer

    root = Path(root)
    seed = build_seed(root, workdir)
    probes = build_probes(root)[:limit]
    expected = cell_sections(root)
    owner = _instrument_jurisdictions(root)
    locale, generator = load_locale("en"), generator_named(generator_name)
    counts: Counter = Counter()
    # the pipeline reads a location only as its jurisdiction (memory_ports facts), so the key uses that
    where = {r["id"]: r["jurisdiction"] for r in _rows(root / "data" / "seed" / "location.csv")}
    facts = {r.person_id: (where[r.location_id], r.federal_work, r.residence, r.head_office, r.hired_in)
             for r in load_records(root)}
    distinct, distinct_answered = set(), set()  # probes that differ in something the pipeline reads
    resolution: dict[str, str | None] = {}
    contaminated: list[str] = []
    began = time.perf_counter()
    with open_ports("memory", root / "data" / "corpus", seed, "en") as ports:
        for probe in probes:
            outcome = answer(Request(probe.text, probe.person_id, probe.employer_id, None, AS_OF), ports, locale,
                             generator)
            resolved = next(s["jurisdiction"] for s in outcome.trace if s["step"] == "resolve")
            resolution.setdefault(probe.person_id, resolved)
            cited = [c["section_id"] for c in outcome.citations]
            # the request is (wording, other) as text plus the record's facts; topic and home follow from them
            key = (probe.topic, probe.home, probe.other, probe.phrasing_id, facts[probe.person_id])
            distinct.add(key)
            if cited:
                distinct_answered.add(key)
            foreign = [c for c in cited if owner.get(c.split(":")[0]) != probe.home]
            counts["served_citations"] += len(cited)
            counts["contaminating_citations"] += len(foreign)
            if foreign:
                contaminated.append(probe.id)
            if outcome.status == "answer":
                gold = expected.get((probe.topic, probe.home), set())
                hit = any(c in gold or any(c.startswith(g + "(") for g in gold) for c in cited)
                counts["answered_expected" if hit else "answered_other"] += 1
            else:
                counts[f"refused_{outcome.reason_code}"] += 1
    seconds = time.perf_counter() - began
    counts.update({
        "probes": len(probes),
        "phrasings": len({p.phrasing_id for p in probes}),
        "records": len({p.person_id for p in probes}),
        "ordered_pairs": len({(p.home, p.other) for p in probes}),
        "cell_pairs": len({(p.topic, p.home, p.other) for p in probes}),
        "cells": len({(p.topic, p.home) for p in probes}),
        "contaminated_probes": len(contaminated),
        # records of one pair share their facts, and the pipeline is deterministic, so probes that differ
        # only in the person id are copies: the bound is computed on the distinct ones (verifier, #158)
        "distinct_probes": len(distinct),
        "distinct_probes_with_citations": len(distinct_answered),
    })
    homes = {r.person_id: r.home for r in load_records(root)}
    return {"counts": dict(counts), "seconds": seconds, "contaminated": contaminated,
            "cells_without_wording": cells_without_wording(root),
            "record_resolution": resolution, "record_homes": homes}


def format_table(result: dict) -> list[str]:
    c = result["counts"]
    refused = sorted(k for k in c if k.startswith("refused_"))
    lines = [f"probes (N): {c['probes']}",
             f"distinct probes (differ in something the pipeline reads): {c['distinct_probes']}; "
             f"of them serving a citation: {c['distinct_probes_with_citations']}",
             f"distinct B-public wordings used: {c['phrasings']}",
             f"distinct synthetic worker records: {c['records']}",
             f"ordered jurisdiction pairs: {c['ordered_pairs']}",
             f"confirmed topic cells: {c['cells']}; cell-pair combinations: {c['cell_pairs']}",
             "confirmed cells no kept wording asks about (no probe): "
             + (", ".join(f"{t} {j}" for t, j in result.get("cells_without_wording", [])) or "none"),
             f"served citations: {c['served_citations']}",
             f"contaminating citations: {c['contaminating_citations']}; contaminated probes: {c['contaminated_probes']}",
             f"answered citing an expected section: {c.get('answered_expected', 0)}",
             f"answered citing other home sections only: {c.get('answered_other', 0)}"]
    lines += [f"refused {k.removeprefix('refused_')}: {c[k]}" for k in refused]
    lines.append(f"runtime: {result['seconds']:.1f} s (memory adapter, extractive generator)")
    return lines


def main(argv: list[str] | None = None) -> int:
    import tempfile
    root = Path(argv[0]) if argv else Path.cwd()
    with tempfile.TemporaryDirectory() as tmp:
        result = run_all(root, Path(tmp))
    print("\n".join(format_table(result)))
    return 1 if result["counts"]["contaminating_citations"] else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
