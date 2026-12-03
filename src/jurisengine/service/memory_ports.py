"""In-memory Ports adapter (DESIGN D9): built from statute fixtures and seed
CSVs; same D1 filter (jurisdiction and in force on the as-of date) as the
Postgres adapter; ranks with BM25. A test double and no-database
fallback, not a second retrieval design."""
import csv
import math
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from ..parser import parse_fixture
from .facts import Employment, Facts, Presence, Residence
from .generator import Retrieved
from .pipeline import Instrument
from .retrieval import Bm25, score, terms
from .concepts import load_concept_scope, rows_for
from .terms import load_term_pairs
from .topics import classify, load_topic_rules, topic_set
from .validator import SectionRef

MIN_SCORE = 2  # shared content terms a provision needs to count as support
TOP_K = 5


@dataclass(frozen=True)
class _Section:
    ref: SectionRef
    citation: str
    text: str  # provision text plus its heading, for matching
    quote: str  # provision text only, for the answer


class MemoryPorts:
    def __init__(self, sections, instruments, tables, topic_rules, refs=None, term_pairs=(), concepts=(),
                 vectors=None):
        """An instance built directly has no term pairs or concept rows unless they are given;
        from_files reads data/terms/term_pair.csv (DESIGN 5.13) and concept_scope.csv (5.18)."""
        self._sections = sections
        # Every provision, including a section whose words are all in its subsections:
        # retrieval skips those, lookup does not (the Postgres adapter has their rows too).
        self._refs = refs if refs is not None else {s.ref.id: s.ref for s in sections}
        self._instruments = instruments
        self._tables = tables
        self._rules = topic_rules
        self._indexes: dict = {}
        self._pairs = tuple(term_pairs)  # DESIGN 5.13, read once when the adapter is built
        self._concepts = tuple(concepts)  # DESIGN 5.18, likewise
        self._vectors = dict(vectors or {})  # section ID -> stored embedding (DESIGN 5.33)

    @classmethod
    def from_files(cls, fixtures: list[Path], seed_dir: Path, lang: str, vectors=None) -> "MemoryPorts":
        if not fixtures:
            raise FileNotFoundError("no statute fixture files given")
        if not Path(seed_dir).is_dir():
            raise FileNotFoundError(f"seed directory not found: {seed_dir}")
        sections, instruments, refs = [], [], {}
        for path in fixtures:
            doc = parse_fixture(Path(path).read_text(encoding="utf-8"))
            inst = doc.instrument
            start = min((p.in_force_from for p in doc.provisions), default=None)  # no sections: no window, as in Postgres
            instruments.append(Instrument(inst.id, "ingested", inst.scope_rule, inst.scope_citation,
                                          inst.scope_url, inst.jurisdiction, start, inst.read_date))
            refs.update({p.id: SectionRef(p.id, inst.jurisdiction, p.in_force_from, None) for p in doc.provisions})
            sections += [_Section(refs[p.id], p.citation, f"{p.heading or ''} {p.text}", p.text)
                         for p in doc.provisions if p.text]
        tables = {f.stem: list(csv.DictReader(f.open(encoding="utf-8"))) for f in Path(seed_dir).glob("*.csv")}
        instruments += [Instrument(r["id"], r["ingest_status"], r["scope_rule"], r["scope_citation"],
                                   r["scope_url"], r["jurisdiction"]) for r in tables.get("instrument", [])]
        return cls(sections, instruments, tables, load_topic_rules(lang), refs, load_term_pairs(),
                   load_concept_scope(), vectors)

    def instruments(self, jurisdiction):
        return [i for i in self._instruments if i.jurisdiction == jurisdiction]

    def instruments_for_rules(self, codes):
        return [i for i in self._instruments if i.scope_rule in codes]

    def classify(self, question):
        return classify(question, self._rules)

    def topic_set(self, question):
        return topic_set(question, self._rules)

    def term_pairs(self):
        return self._pairs

    def concept_scope(self, topic, jurisdiction):
        return rows_for(self._concepts, topic, jurisdiction)

    def cell_status(self, topic, jurisdiction):
        rows = [r for r in self._tables.get("topic_cell", [])
                if r["topic"] == topic and r["jurisdiction"] == jurisdiction]
        return rows[0]["status"] if rows else None

    def retrieve(self, question, jurisdiction, as_of, needed=MIN_SCORE):
        return self._ranked(question, jurisdiction, as_of, in_force=True, needed=needed)

    def dense(self, question, vector, jurisdiction, as_of, needed=MIN_SCORE):
        """DESIGN 5.33: the D1 pool (in force, this jurisdiction) ranked by cosine similarity to
        `vector`, ties by section ID; only provisions with a stored vector that pass the support rule."""
        wanted = terms(question)
        pool, _ = self._index(jurisdiction, as_of, True)
        scored = [(_cosine(vector, self._vectors[i]), i) for i in pool
                  if i in self._vectors and score(wanted, pool[i].text) >= needed]
        scored.sort(key=lambda p: (-p[0], p[1].encode()))
        return [Retrieved(i, pool[i].citation, pool[i].quote, round(v, 4)) for v, i in scored[:TOP_K]]

    def has_vectors(self, jurisdiction):
        return any(self._refs[i].jurisdiction == jurisdiction for i in self._vectors if i in self._refs)

    def cell_sections(self, topic, jurisdiction, as_of):
        """The cell's sections in section ID order, kept only when in force and with text (5.5)."""
        by_id = {s.ref.id: s for s in self._sections}
        ids = sorted(r["section_id"] for r in self._tables.get("topic_cell_section", [])
                     if r["topic"] == topic and r["jurisdiction"] == jurisdiction)
        return [Retrieved(i, by_id[i].citation, by_id[i].quote, 0.0) for i in ids
                if i in by_id and by_id[i].ref.jurisdiction == jurisdiction and _in_force(by_id[i].ref, as_of)]

    def exists_out_of_force(self, question, jurisdiction, as_of, needed=MIN_SCORE):
        return bool(self._ranked(question, jurisdiction, as_of, in_force=False, needed=needed))

    def provision_text(self, section_id, as_of):
        """The section's text, then each in-force descendant's, in byte order of ID (5.10)."""
        rows = sorted((s for s in self._sections
                       if (s.ref.id == section_id or s.ref.id.startswith(section_id + "("))
                       and _in_force(s.ref, as_of) and s.quote), key=lambda s: s.ref.id.encode())
        return "\n".join(s.quote for s in rows)

    def trace_store(self):
        """A new, empty store: the memory adapter keeps no traces between calls (DESIGN 5.11)."""
        from .trace_store import MemoryTraceStore
        return MemoryTraceStore()

    def section_hit(self, section_id, as_of):
        """The section as one hit: its citation and provision_text; None out of force or empty (5.29)."""
        ref = self._refs.get(section_id)
        text = self.provision_text(section_id, as_of) if ref is not None and _in_force(ref, as_of) else ""
        if not text:
            return None
        # a section row holding only subsections has no text row here: its citation is a
        # descendant's with the bracketed parts dropped ("ESA 2000, s. 22(1)" -> "ESA 2000, s. 22")
        row = next(s for s in self._sections if s.ref.id == section_id or s.ref.id.startswith(section_id + "("))
        short = row.citation.split(", s.")[0]
        return Retrieved(section_id, f"{short}, s. {section_id.split(':s', 1)[1]}", text, 0.0)

    def lookup(self, section_id):
        return self._refs.get(section_id)

    def facts(self, person_id, employer_id):
        jurisdiction_of = {r["id"]: r["jurisdiction"] for r in self._tables.get("location", [])}
        rows = [r for r in self._tables.get("employment_event", [])
                if r["person_id"] == person_id and r["employer_id"] == employer_id]
        unknown = {r["location_id"] for r in rows} - jurisdiction_of.keys()
        if unknown:
            raise ValueError(f"employment events name unknown locations: {sorted(unknown)}")
        jobs = tuple(Employment(jurisdiction_of[r["location_id"]], _federal(r["federal_work"]),
                                r["hired_in"] or None, _date(r["effective_from"]), _date(r["effective_to"]))
                     for r in rows)
        homes = tuple(Residence(r["jurisdiction"], r["kind"], _date(r["effective_from"]), _date(r["effective_to"]))
                      for r in self._tables.get("person_residence", []) if r["person_id"] == person_id)
        offices = tuple(Presence(r["jurisdiction"], r["kind"], _date(r["effective_from"]), _date(r["effective_to"]))
                        for r in self._tables.get("employer_presence", []) if r["employer_id"] == employer_id)
        return Facts(jobs, homes, offices)

    def _ranked(self, question, jurisdiction, as_of, in_force, needed=MIN_SCORE):
        """D1 first: only the jurisdiction's provisions in (or, for the
        NOT_IN_FORCE check, out of) force on the as-of date are indexed and
        ranked with BM25; a provision counts as support only if it shares
        `needed` content terms with the question (MIN_SCORE; a term pair's word count, 5.13)."""
        wanted = terms(question)
        pool, index = self._index(jurisdiction, as_of, in_force)
        hits = [(pool[i], v) for i, v in index.rank(wanted) if score(wanted, pool[i].text) >= needed]
        return [Retrieved(s.ref.id, s.citation, s.quote, round(v, 4)) for s, v in hits[:TOP_K]]

    def _index(self, jurisdiction, as_of, in_force):
        key = (jurisdiction, as_of, in_force)
        if key not in self._indexes:
            pool = {s.ref.id: s for s in self._sections
                    if s.ref.jurisdiction == jurisdiction and _in_force(s.ref, as_of) == in_force}
            self._indexes[key] = (pool, Bm25({i: s.text for i, s in pool.items()}))
        return self._indexes[key]


def _cosine(a, b) -> float:
    norm = math.sqrt(sum(x * x for x in a)) * math.sqrt(sum(y * y for y in b))
    return sum(x * y for x, y in zip(a, b)) / norm if norm else 0.0


def _in_force(ref: SectionRef, as_of: date) -> bool:
    return ref.in_force_from <= as_of and (ref.in_force_to is None or as_of < ref.in_force_to)


def _date(value: str) -> date | None:
    return date.fromisoformat(value) if value else None


def _federal(value: str) -> bool | None:
    """Seed CSV flag: true, false, or blank for unknown (DESIGN 3.1, review #38 B5)."""
    flags = {"true": True, "false": False, "": None}
    if value not in flags:
        raise ValueError(f"employment_event.federal_work must be true, false or blank, not {value!r}")
    return flags[value]
