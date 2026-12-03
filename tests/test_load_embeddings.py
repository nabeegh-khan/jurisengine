"""The loader writes stored vectors into section_text.embedding (DESIGN 5.33); a vector for a
provision that is not loaded is a load error, not a silent skip."""
from pathlib import Path

import pytest

from jurisengine.load import LoadError
from jurisengine.load.embeddings import load_embeddings
from jurisengine.load.fixtures import load_fixtures
from jurisengine.service.embedding import DIMENSION

pytestmark = pytest.mark.db

FIXTURE = Path(__file__).parent / "fixtures" / "sample_act.txt"


def _first_id(conn):
    return conn.execute("SELECT section_id FROM section_text WHERE lang = 'en' ORDER BY section_id LIMIT 1").fetchone()[0]


def test_vectors_are_written_to_the_column(conn):
    load_fixtures(conn, [FIXTURE])
    sid = _first_id(conn)
    assert load_embeddings(conn, {sid: [0.25] * DIMENSION}) == 1
    stored = conn.execute("SELECT embedding FROM section_text WHERE section_id = %s", (sid,)).fetchone()[0]
    assert stored.to_list() == pytest.approx([0.25] * DIMENSION)


def test_a_vector_for_an_unloaded_provision_is_a_load_error(conn):
    load_fixtures(conn, [FIXTURE])
    with pytest.raises(LoadError):
        load_embeddings(conn, {"nowhere:s1": [0.25] * DIMENSION})
