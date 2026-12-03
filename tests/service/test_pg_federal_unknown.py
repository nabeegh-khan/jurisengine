"""Review #38 B5 through the Postgres adapter: a blank CSV flag loads as NULL and reads as unknown."""
from datetime import date

import pytest

from jurisengine.load import load_all
from jurisengine.service.memory_ports import MemoryPorts
from jurisengine.service.pg_ports import PgPorts
from jurisengine.service.resolver import resolve
from test_pg_ports import FIXTURES, SEED

pytestmark = pytest.mark.db
AS_OF = date(2026, 11, 12)


def test_blank_federal_flag_loads_as_null_and_leaves_the_worker_unresolved(conn, tmp_path):
    corpus, seed = tmp_path / "corpus", tmp_path / "seed"
    corpus.mkdir()
    seed.mkdir()
    for name, body in FIXTURES.items():
        (corpus / name).write_text(body, encoding="utf-8")
    for name, body in SEED.items():
        if name == "employment_event.csv":
            body = body.replace("ev1,p1,e1,l1,hire,false,", "ev1,p1,e1,l1,hire,,")
        (seed / name).write_text(body, encoding="utf-8")
    load_all(conn, sorted(corpus.glob("*.txt")), seed)  # COPY: an unquoted empty field is NULL
    assert conn.execute("SELECT federal_work FROM employment_event WHERE id = 'ev1'").fetchone() == (None,)
    pg = PgPorts(conn, "en").facts("p1", "e1")
    memory = MemoryPorts.from_files(sorted(corpus.glob("*.txt")), seed, "en").facts("p1", "e1")
    assert pg.employments[0].federal_work is None and memory.employments[0].federal_work is None
    r = resolve(pg, AS_OF)
    assert (r.reason, r.clarify) == ("JURISDICTION_UNRESOLVED", ("federal_work",))
