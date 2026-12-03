"""DESIGN 5.13 on the Postgres adapter: the French question routed through a term pair gives the
same status, jurisdiction, topic, terms, query and pinned sections as on the memory adapter, and
both cite the pinned sections first (real fixtures and seed)."""
from datetime import date
from pathlib import Path

import pytest

from jurisengine.load import load_all
from jurisengine.service.locale import load_locale
from jurisengine.service.memory_ports import MemoryPorts
from jurisengine.service.pg_ports import PgPorts
from jurisengine.service.pipeline import Request, answer

pytestmark = pytest.mark.db

ROOT = Path(__file__).resolve().parents[2]
AS_OF = date(2026, 11, 12)
FRENCH = "J'ai travaillé 46 heures cette semaine. Ai-je droit à des heures supplémentaires ?"


def summary(outcome):
    """What both adapters must agree on. The citations after the pinned ones are left out: they
    come from ranking the query, ts_rank on Postgres and BM25 in memory (DESIGN 5.13, test 7)."""
    topic = next(s for s in outcome.trace if s["step"] == "topic")
    retrieve = next(s for s in outcome.trace if s["step"] == "retrieve")
    pinned = retrieve["pinned"]
    cited = [c["section_id"] for c in outcome.citations]
    return (outcome.status, outcome.jurisdiction, topic["topic"], topic.get("terms"), retrieve.get("query"),
            pinned, cited[:len(pinned)] == pinned)


def test_the_french_question_agrees_across_adapters(conn):
    fixtures, seed = sorted((ROOT / "data" / "corpus").glob("*.txt")), ROOT / "data" / "seed"
    load_all(conn, fixtures, seed)
    request = Request(FRENCH, "p-chen", "e-bank", None, AS_OF)
    locale = load_locale("en")
    pg = answer(request, PgPorts(conn, "en"), locale)
    memory = answer(request, MemoryPorts.from_files(fixtures, seed, "en"), locale)
    assert summary(pg) == summary(memory)
    assert summary(pg)[:3] == ("answer", "CA", "overtime_weekly")
    assert summary(pg)[4:] == ("overtime", ["ca-clc-1985:s169(1)", "ca-clc-1985:s174(1)"], True)
