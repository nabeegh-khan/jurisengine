"""DESIGN 6.10: the refusal cases and answerable controls, each expected code computed from the data
(instrument list and corpus headers, concept rows, the corpus's sections, the record's facts)."""
import csv
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path

from ..reference import JURISDICTIONS
from .paired import AS_OF, LOADED, confirmed_cells, load_phrasings

FAR_DATE = date(2027, 7, 1)
FROM = "2025-01-01"
ENDED = "2026-01-01"  # before AS_OF
# DESIGN 6.10 kind 4: work locations (by jurisdiction) and federal status of each record; "" is unknown
MISSING_FACTS = {"no_work": ((), "false"), "work_on_bc": (("CA-ON", "CA-BC"), "false"),
                 "work_ab_on": (("CA-AB", "CA-ON"), "false"), "federal_unknown_ab": (("CA-AB",), "")}
# the clarifying fact each candidate scope rule asks for (DESIGN 5.3 rule 3), restated from DESIGN, not imported
RULE_FACT = {"CA-ON": "on_home_base", "CA-BC": "bc_connection", "CA-QC": "qc_employer_presence"}
RULE_ORDER = ("federal", "CA-ON", "CA-BC", "CA-QC")


@dataclass(frozen=True)
class Case:
    id: str
    kind: str
    text: str
    home: str
    condition: str
    person_id: str | None
    employer_id: str | None
    jurisdiction: str | None
    as_of: date
    expected_code: str
    expected_clarify: tuple[str, ...] = ()


def _rows(path: Path) -> list[dict]:
    with path.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def _headers(root: Path) -> list[dict[str, str]]:
    heads = []
    for path in sorted((Path(root) / "data" / "corpus").glob("*.txt")):
        lines = path.read_text(encoding="utf-8").splitlines()[:20]
        heads.append({k.strip(): v.strip() for k, v in (line[1:].split(" ", 1) for line in lines
                                                        if line.startswith("@") and " " in line)})
    return heads


def ingested_instruments(root: Path) -> dict[str, list[str]]:
    found: dict[str, list[str]] = {}
    for h in _headers(root):
        found.setdefault(h["jurisdiction"], []).append(h["instrument"])
    for r in _rows(Path(root) / "data" / "seed" / "instrument.csv"):
        if r["ingest_status"] == "ingested":
            found.setdefault(r["jurisdiction"], []).append(r["id"])
    return found


def unloaded_jurisdictions(root: Path) -> list[str]:
    loaded = ingested_instruments(root)
    return [j["code"] for j in JURISDICTIONS if j["code"] not in loaded]


def windows(root: Path) -> dict[str, tuple[date, date]]:
    """Each loaded jurisdiction's window (DESIGN 5.8): from its in-force date to its read date."""
    spans: dict[str, tuple[date, date]] = {}
    for h in _headers(root):
        start, end = date.fromisoformat(h["in_force_from"]), date.fromisoformat(h["read_date"])
        if h["jurisdiction"] in spans:
            raise ValueError(f"two loaded statutes for {h['jurisdiction']}: the window rule needs one")
        spans[h["jurisdiction"]] = (start, end)
    return spans


def _concept_rows(root: Path) -> set[tuple[str, str]]:
    return {(r["topic"], r["jurisdiction"]) for r in _rows(Path(root) / "data" / "terms" / "concept_scope.csv")}


def _absent_number(start: int, instruments: list[str], lookup) -> int:
    n = start
    while any(lookup(f"{i}:s{n}") is not None for i in instruments):
        n += 1
    return n


def expected_clarify(locations: tuple[str, ...], federal: str) -> tuple[str, ...]:
    """DESIGN 6.10 kind 4: no work asks where; each candidate rule asks its fact, in rule order."""
    if not locations:
        return ("work_location",)
    several = len(set(locations)) > 1
    asks = {"federal": "federal_work"} if federal == "" else {}
    asks.update({j: RULE_FACT[j] for j in locations if several and j in RULE_FACT})
    return tuple(asks[k] for k in RULE_ORDER if k in asks)


def _lower_first(text: str) -> str:
    return text[:1].lower() + text[1:]


def build_cases(root: Path) -> list[Case]:
    from ..service.adapters import open_ports
    root = Path(root)
    wordings = sorted(load_phrasings(root), key=lambda p: p.id)
    cases: list[Case] = []
    for j in unloaded_jurisdictions(root):
        slug = j[3:].lower()
        cases += [Case(f"nc|{j}|{w.id}", "not_covered", w.text, j, j, f"p-rf-{slug}", f"e-rf-{slug}", None, AS_OF,
                       "NOT_COVERED") for w in wordings]
    concepts = _concept_rows(root)
    for r in _rows(root / "data" / "refusals" / "out_of_scope.csv"):
        for home in sorted(LOADED):
            code = "NOT_COVERED" if (r["concept"], home) in concepts else "NO_SUPPORT"
            cases.append(Case(f"os|{home}|{r['id']}", "out_of_scope", r["text"], home, "", None, None, home, AS_OF, code))
    owned = ingested_instruments(root)
    with open_ports("memory", root / "data" / "corpus", root / "data" / "seed", "en") as ports:
        for i, w in enumerate(wordings):
            for home in sorted(LOADED):
                n = _absent_number(900 + i, owned[home], ports.lookup)
                text = f"Under section {n} of my employment standards law, {_lower_first(w.text)}"
                cases.append(Case(f"as|{home}|{w.id}", "absent_section", text, home, f"s{n}", None, None, home,
                                  AS_OF, "NO_SUPPORT"))
    for condition, (locations, federal) in MISSING_FACTS.items():
        cases += [Case(f"mf|{condition}|{w.id}", "missing_facts", w.text, "none", condition, f"p-rf-{condition}",
                       f"e-rf-{condition}", None, AS_OF, "JURISDICTION_UNRESOLVED", expected_clarify(locations, federal))
                  for w in wordings]
    for home, (start, end) in sorted(windows(root).items()):
        for day in (start - timedelta(days=1), end + timedelta(days=1), FAR_DATE):
            cases += [Case(f"ow|{home}|{day.isoformat()}|{w.id}", "outside_window", w.text, home, day.isoformat(),
                           None, None, home, day, "OUTSIDE_CONSOLIDATION") for w in wordings]
    return cases


def build_controls(root: Path) -> list[Case]:
    """The same wordings in each loaded home whose topic has a confirmed cell: expected an answer."""
    confirmed = set(confirmed_cells(root))
    return [Case(f"ctl|{home}|{w.id}", "control", w.text, home, "", None, None, home, AS_OF, "answer")
            for w in sorted(load_phrasings(root), key=lambda p: p.id) for home in sorted(LOADED)
            if (w.topic, home) in confirmed]


def seed_rows(root: Path) -> dict[str, list[list[str]]]:
    """Run-time seed rows: a worker wholly in each unloaded jurisdiction, and the missing-facts records."""
    loc = {"CA-ON": "l-tor", "CA-BC": "l-van", "CA-AB": "l-cgy"}
    rows: dict[str, list[list[str]]] = {k: [] for k in ("location", "person", "person_residence", "employer",
                                                       "employer_presence", "employment_event")}
    for j in unloaded_jurisdictions(root):
        slug = j[3:].lower()
        p, e = f"p-rf-{slug}", f"e-rf-{slug}"
        rows["location"].append([f"l-rf-{slug}", j, FROM, ""])
        rows["person"].append([p])
        rows["person_residence"] += [[p, j, kind, FROM, ""] for kind in ("residence", "domicile")]
        rows["employer"].append([e])
        rows["employer_presence"].append([e, j, "head_office", FROM, ""])
        rows["employment_event"].append([f"ev-rf-{slug}", p, e, f"l-rf-{slug}", "hire", "false", j, FROM, ""])
    for condition, (locations, federal) in MISSING_FACTS.items():
        p, e = f"p-rf-{condition}", f"e-rf-{condition}"
        home = locations[0] if locations else "CA-ON"
        rows["person"].append([p])
        rows["person_residence"] += [[p, home, kind, FROM, ""] for kind in ("residence", "domicile")]
        rows["employer"].append([e])
        rows["employer_presence"].append([e, home, "head_office", FROM, ""])
        rows["employment_event"] += [[f"ev-rf-{condition}-{n}", p, e, loc[j], "hire", federal, home, FROM, ""]
                                     for n, j in enumerate(locations, 1)]
        if not locations:  # no work in the period: a job in Ontario that ended before the run date
            rows["employment_event"].append([f"ev-rf-{condition}-0", p, e, "l-tor", "hire", federal, home, FROM,
                                             ENDED])
    return rows
