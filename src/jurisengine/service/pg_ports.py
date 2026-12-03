"""Postgres Ports adapter (DESIGN 5.4): plain SQL over the section 3.1 tables. Retrieval
keeps the D1 filter inside the WHERE clause and ranks with full-text search, ts_rank
(D9, chosen on the dev split). Query terms and the support rule are the in-memory
adapter's; the two differ in ranking and, at the margins, in candidates (Postgres
stems words and has its own stopword list)."""
from datetime import date

from .facts import Employment, Facts, Presence, Residence
from .generator import Retrieved
from .memory_ports import MIN_SCORE, TOP_K
from .pipeline import Instrument
from .retrieval import score, terms
from .concepts import load_concept_scope, rows_for
from .terms import load_term_pairs
from .topics import classify, load_topic_rules, topic_set
from .validator import SectionRef

NORMALIZATION = 1  # ts_rank divides by 1 + log(document length); chosen on the dev split (D9, DECISIONS)

_DOCUMENT = "to_tsvector('english', coalesce(s.heading, '') || ' ' || t.text)"
RETRIEVE_SQL = f"""
SELECT s.id, s.citation, t.text, coalesce(s.heading, '') || ' ' || t.text AS matched,
       ts_rank({_DOCUMENT}, q.query, %(normalization)s) AS rank
FROM section s
JOIN section_text t ON t.section_id = s.id
CROSS JOIN websearch_to_tsquery('english', %(query)s) AS q(query)
WHERE s.jurisdiction = %(jurisdiction)s
  AND in_force_on(s.in_force_from, s.in_force_to, %(as_of)s) = %(in_force)s
  AND t.lang = %(lang)s
  AND t.text <> ''  -- as in the in-memory adapter: a section whose words are all in its subsections
  AND {_DOCUMENT} @@ q.query
ORDER BY rank DESC, s.id
"""
# DESIGN 5.33: the same D1 WHERE as RETRIEVE_SQL, ranked by cosine distance; exact scan, no index.
# The support rule is applied in Python over every row, as for full-text search.
DENSE_SQL = """
SELECT s.id, s.citation, t.text, coalesce(s.heading, '') || ' ' || t.text AS matched,
       t.embedding <=> %(vector)s::vector AS distance
FROM section s
JOIN section_text t ON t.section_id = s.id
WHERE s.jurisdiction = %(jurisdiction)s
  AND in_force_on(s.in_force_from, s.in_force_to, %(as_of)s)
  AND t.lang = %(lang)s
  AND t.text <> ''
  AND t.embedding IS NOT NULL
ORDER BY distance, s.id COLLATE "C"
"""
INSTRUMENT_COLUMNS = ("i.id, i.ingest_status, i.scope_rule, i.scope_citation, i.scope_url, i.jurisdiction,"
                      " (SELECT min(s.in_force_from) FROM section s WHERE s.instrument_id = i.id),"
                      " CASE WHEN i.ingest_status = 'ingested' THEN i.read_date END")


class PgPorts:
    def __init__(self, conn, lang: str):
        self._conn = conn
        self._lang = lang
        self._rules = load_topic_rules(lang)
        self._pairs = load_term_pairs()  # DESIGN 5.13: a data file, as the topic rules are
        self._concepts = load_concept_scope()  # DESIGN 5.18: a data file, as the term rows are

    def instruments(self, jurisdiction):
        rows = self._conn.execute(f"SELECT {INSTRUMENT_COLUMNS} FROM instrument i WHERE i.jurisdiction = %s"
                                  " ORDER BY id", (jurisdiction,)).fetchall()
        return [Instrument(*row) for row in rows]

    def instruments_for_rules(self, codes):
        rows = self._conn.execute(f"SELECT {INSTRUMENT_COLUMNS} FROM instrument i WHERE i.scope_rule = ANY(%s)"
                                  " ORDER BY id", (list(codes),)).fetchall()
        return [Instrument(*row) for row in rows]

    def classify(self, question):
        return classify(question, self._rules)

    def topic_set(self, question):
        return topic_set(question, self._rules)

    def term_pairs(self):
        return self._pairs

    def concept_scope(self, topic, jurisdiction):
        return rows_for(self._concepts, topic, jurisdiction)

    def cell_status(self, topic, jurisdiction):
        row = self._conn.execute("SELECT status FROM topic_cell WHERE topic = %s AND jurisdiction = %s",
                                 (topic, jurisdiction)).fetchone()
        return row[0] if row else None

    def retrieve(self, question, jurisdiction, as_of, needed=MIN_SCORE):
        return self._ranked(question, jurisdiction, as_of, in_force=True, needed=needed)

    def dense(self, question, vector, jurisdiction, as_of, needed=MIN_SCORE):
        """DESIGN 5.33: provisions passing D1 and the support rule, nearest first, ties by section ID."""
        wanted = terms(question)
        rows = self._conn.execute(DENSE_SQL, {
            "vector": "[" + ",".join(repr(float(x)) for x in vector) + "]", "jurisdiction": jurisdiction,
            "as_of": as_of, "lang": self._lang}).fetchall()
        hits = [Retrieved(sid, citation, text, round(1.0 - float(distance), 4))
                for sid, citation, text, matched, distance in rows if score(wanted, matched) >= needed]
        return hits[:TOP_K]

    def has_vectors(self, jurisdiction):
        return self._conn.execute(
            "SELECT EXISTS (SELECT 1 FROM section s JOIN section_text t ON t.section_id = s.id"
            " WHERE s.jurisdiction = %s AND t.lang = %s AND t.embedding IS NOT NULL)",
            (jurisdiction, self._lang)).fetchone()[0]

    def cell_sections(self, topic, jurisdiction, as_of):
        """The cell's sections in section ID order, kept only when in force and with text (5.5)."""
        rows = self._conn.execute(
            "SELECT s.id, s.citation, t.text FROM topic_cell_section c"
            " JOIN section s ON s.id = c.section_id AND s.jurisdiction = c.jurisdiction"
            " JOIN section_text t ON t.section_id = s.id AND t.lang = %(lang)s"
            " WHERE c.topic = %(topic)s AND c.jurisdiction = %(jurisdiction)s AND t.text <> ''"
            "   AND in_force_on(s.in_force_from, s.in_force_to, %(as_of)s)"
            " ORDER BY s.id COLLATE \"C\"",  # byte order, as Python sorts the in-memory adapter's IDs
            {"lang": self._lang, "topic": topic, "jurisdiction": jurisdiction, "as_of": as_of}).fetchall()
        return [Retrieved(sid, citation, text, 0.0) for sid, citation, text in rows]

    def exists_out_of_force(self, question, jurisdiction, as_of, needed=MIN_SCORE):
        return bool(self._ranked(question, jurisdiction, as_of, in_force=False, needed=needed))

    def provision_text(self, section_id, as_of):
        """The section's text, then each in-force descendant's, in byte order of ID (5.10)."""
        rows = self._conn.execute(
            "SELECT t.text FROM section s"
            " JOIN section_text t ON t.section_id = s.id AND t.lang = %(lang)s"
            " WHERE (s.id = %(id)s OR left(s.id, length(%(id)s) + 1) = %(id)s || '(')"
            "   AND t.text <> '' AND in_force_on(s.in_force_from, s.in_force_to, %(as_of)s)"
            " ORDER BY s.id COLLATE \"C\"",
            {"lang": self._lang, "id": section_id, "as_of": as_of}).fetchall()
        return "\n".join(r[0] for r in rows)

    def trace_store(self):
        """answer_trace on this adapter's connection (DESIGN 5.9, 5.11)."""
        from .trace_store import PgTraceStore
        return PgTraceStore(self._conn)

    def section_hit(self, section_id, as_of):
        """The section as one hit: its citation and provision_text; None out of force or empty (5.29)."""
        row = self._conn.execute("SELECT citation FROM section WHERE id = %(id)s"
                                 " AND in_force_on(in_force_from, in_force_to, %(as_of)s)",
                                 {"id": section_id, "as_of": as_of}).fetchone()
        if row is None:
            return None
        text = self.provision_text(section_id, as_of)
        return Retrieved(section_id, row[0], text, 0.0) if text else None

    def lookup(self, section_id):
        row = self._conn.execute("SELECT id, jurisdiction, in_force_from, in_force_to FROM section"
                                 " WHERE id = %s", (section_id,)).fetchone()
        return SectionRef(*row) if row else None

    def facts(self, person_id, employer_id):
        jobs = self._conn.execute(
            "SELECT l.jurisdiction, e.federal_work, e.hired_in, e.effective_from, e.effective_to"
            " FROM employment_event e JOIN location l ON l.id = e.location_id"
            " WHERE e.person_id = %s AND e.employer_id = %s ORDER BY e.id",
            (person_id, employer_id)).fetchall()
        homes = self._conn.execute(
            "SELECT jurisdiction, kind, effective_from, effective_to FROM person_residence"
            " WHERE person_id = %s ORDER BY effective_from, kind", (person_id,)).fetchall()
        offices = self._conn.execute(
            "SELECT jurisdiction, kind, effective_from, effective_to FROM employer_presence"
            " WHERE employer_id = %s ORDER BY effective_from, jurisdiction, kind", (employer_id,)).fetchall()
        return Facts(tuple(Employment(*r) for r in jobs), tuple(Residence(*r) for r in homes),
                     tuple(Presence(*r) for r in offices))

    def _ranked(self, question, jurisdiction, as_of: date, in_force: bool,
                needed: int = MIN_SCORE) -> list[Retrieved]:
        """D1 in SQL; then the in-memory adapter's support rule (`needed` shared content words)
        over every matched row: a row cap before the rule could drop a supported provision."""
        wanted = terms(question)
        if not wanted:
            return []
        rows = self._conn.execute(RETRIEVE_SQL, {
            "query": " or ".join(sorted(wanted)), "jurisdiction": jurisdiction, "as_of": as_of,
            "in_force": in_force, "lang": self._lang,
            "normalization": NORMALIZATION}).fetchall()
        hits = [Retrieved(sid, citation, text, round(float(rank), 4))
                for sid, citation, text, matched, rank in rows if score(wanted, matched) >= needed]
        return hits[:TOP_K]
