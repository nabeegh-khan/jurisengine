"""Load statute fixtures (DESIGN 3.4) into instrument, section and section_text."""
from collections.abc import Iterable
from pathlib import Path

from ..parser import parse_fixture

INSTRUMENT_SQL = """
INSERT INTO instrument (id, jurisdiction, title, short_cite, kind, consolidation_date,
    source_url, licence, ingest_status, read_date, read_method, scope_rule,
    scope_citation, scope_url)
VALUES (%(id)s, %(jurisdiction)s, %(title)s, %(short_cite)s, %(kind)s, %(consolidation_date)s,
    %(source_url)s, %(licence)s, 'ingested', %(read_date)s, %(read_method)s, %(scope_rule)s,
    %(scope_citation)s, %(scope_url)s)
"""
SECTION_SQL = """
INSERT INTO section (id, instrument_id, jurisdiction, parent_id, level, number, citation,
    heading, in_force_from)
VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
"""
TEXT_SQL = "INSERT INTO section_text (section_id, lang, text) VALUES (%s, 'en', %s)"


def load_fixtures(conn, paths: Iterable[Path]) -> int:
    """Insert each fixture's instrument and provisions; return the provision count.

    Provisions arrive parent-first from the parser, so self-references resolve.
    """
    total = 0
    for path in paths:
        doc = parse_fixture(Path(path).read_text(encoding="utf-8"))
        inst = doc.instrument
        with conn.cursor() as cur:
            cur.execute(INSTRUMENT_SQL, vars(inst))
            cur.executemany(SECTION_SQL, [
                (p.id, inst.id, inst.jurisdiction, p.parent_id, p.level, p.number,
                 p.citation, p.heading, p.in_force_from) for p in doc.provisions])
            # A provision whose wording sits in its children has no text row (DESIGN 3.4).
            cur.executemany(TEXT_SQL, [(p.id, p.text) for p in doc.provisions if p.text.strip()])
        total += len(doc.provisions)
    return total
