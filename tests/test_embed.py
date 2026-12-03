"""Corpus vectors (DESIGN 5.33): one vector per provision with text, over heading + text, written
to and read from a JSON-lines file that names the model; the command embeds in batches."""
import json

import pytest

from jurisengine.embed import corpus_texts, read_vectors, write_vectors
from jurisengine.embed.__main__ import main
from jurisengine.service.embedding import DIMENSION, MODEL

FIXTURE = """@instrument t-on
@jurisdiction CA-ON
@title Test Act
@short_cite TA
@kind statute
@consolidation_date 2026-11-09
@in_force_from 2026-01-01
@source_url https://example.org/t
@licence test
@read_date 2026-11-12
@read_method test
@scope_rule work_location
@scope_citation TA, s. 3(1)
@scope_url https://example.org/t#s3
# Overtime threshold
22 (1) An employer shall pay overtime pay after 44 hours in a work week.
33 (1) An employer shall give a vacation of two weeks.
"""


@pytest.fixture
def fixtures(tmp_path):
    folder = tmp_path / "corpus"
    folder.mkdir()
    (folder / "t-on.txt").write_text(FIXTURE, encoding="utf-8")
    return folder


def test_the_embedded_text_is_heading_and_text_as_full_text_search_ranks_it(fixtures):
    rows = corpus_texts(sorted(fixtures.glob("*.txt")))
    assert rows == [("t-on:s22(1)", "en", "Overtime threshold An employer shall pay overtime pay after 44 hours in a work week."),
                    ("t-on:s33(1)", "en", "Overtime threshold An employer shall give a vacation of two weeks.")]
    # the parser keeps a heading until the next one, so s. 33(1) carries it too, as in both adapters


def test_vectors_round_trip_through_the_file(tmp_path):
    path = tmp_path / "v.jsonl"
    write_vectors(path, [("a:s1", "en", [0.5] * DIMENSION)])
    assert read_vectors(path) == {"a:s1": [0.5] * DIMENSION}
    assert json.loads(path.read_text(encoding="utf-8"))["model"] == MODEL


@pytest.mark.parametrize("row", [
    {"section_id": "a:s1", "lang": "en", "model": "other/model", "embedding": [0.5] * DIMENSION},
    {"section_id": "a:s1", "lang": "en", "model": MODEL, "embedding": [0.5] * 3},
])
def test_a_vector_of_another_model_or_size_is_refused(tmp_path, row):
    path = tmp_path / "v.jsonl"
    path.write_text(json.dumps(row) + "\n", encoding="utf-8")
    with pytest.raises(ValueError):
        read_vectors(path)


def test_the_command_embeds_every_provision_in_batches(fixtures, tmp_path, monkeypatch):
    batches = []

    def fake(texts):
        batches.append(list(texts))
        return [[float(len(t))] * DIMENSION for t in texts]

    monkeypatch.setattr("jurisengine.embed.__main__.embedder_from_env", lambda: fake)
    out = tmp_path / "v.jsonl"
    assert main(["--fixtures", str(fixtures), "--out", str(out), "--batch", "1"]) == 0
    assert len(batches) == 2
    assert sorted(read_vectors(out)) == ["t-on:s22(1)", "t-on:s33(1)"]


def test_the_command_without_a_key_is_an_input_error(fixtures, tmp_path, monkeypatch):
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    assert main(["--fixtures", str(fixtures), "--out", str(tmp_path / "v.jsonl")]) == 2
    assert not (tmp_path / "v.jsonl").exists()
