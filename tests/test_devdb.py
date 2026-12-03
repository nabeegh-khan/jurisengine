"""jurisengine.devdb: a persistent local database for development (D10)."""
import importlib.util
from pathlib import Path

import psycopg
import pytest

from jurisengine.devdb import start

pytestmark = pytest.mark.skipif(importlib.util.find_spec("pgserver") is None,
                                reason="pgserver not installed")
FIXTURE = Path(__file__).parent / "fixtures" / "sample_act.txt"


def test_start_applies_schema_once_and_loads(tmp_path):
    server, uri = start(tmp_path / "pg", fixtures=[FIXTURE])
    try:
        with psycopg.connect(uri) as conn:
            assert conn.execute("SELECT count(*) FROM section").fetchone()[0] == 20
        with pytest.warns(UserWarning, match="already has the schema"):
            _, uri2 = start(tmp_path / "pg", fixtures=[FIXTURE])  # no reload, no duplicate
        with psycopg.connect(uri2) as conn:
            assert conn.execute("SELECT count(*) FROM section").fetchone()[0] == 20
    finally:
        server.cleanup()
