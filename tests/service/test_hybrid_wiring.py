"""The hybrid switch (DESIGN 5.33): `--retrieval hybrid` and `--embeddings FILE` on ask, run and
demo; keyword by default; the deployed page wraps its adapter only when JRAG_RETRIEVAL=hybrid."""
from pathlib import Path

import pytest

from jurisengine.embed import write_vectors
from jurisengine.service.adapters import open_ports
from jurisengine.service.cli import _parser
from jurisengine.service.embedding import DIMENSION
from jurisengine.service.hybrid import HybridPorts
from jurisengine.service.memory_ports import MemoryPorts

ROOT = Path(__file__).resolve().parents[2]
CORPUS, SEED = ROOT / "data" / "corpus", ROOT / "data" / "seed"


@pytest.mark.parametrize("command", ["ask", "run", "demo"])
def test_the_commands_that_retrieve_take_the_switch_and_default_to_keyword(command):
    extra = {"ask": ["q"], "run": ["--out", "x"], "demo": []}[command]
    args = _parser().parse_args([command, "--seed", "s", *extra])
    assert (args.retrieval, args.embeddings) == ("keyword", None)
    args = _parser().parse_args([command, "--seed", "s", "--retrieval", "hybrid", "--embeddings", "v.jsonl", *extra])
    assert (args.retrieval, args.embeddings) == ("hybrid", Path("v.jsonl"))


def test_keyword_retrieval_gives_the_plain_adapter():
    with open_ports("memory", CORPUS, SEED, "en") as ports:
        assert isinstance(ports, MemoryPorts)


def test_hybrid_retrieval_wraps_the_adapter_with_the_files_vectors(tmp_path, monkeypatch):
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    path = tmp_path / "v.jsonl"
    write_vectors(path, [("on-esa-2000:s22(1)", "en", [1.0] * DIMENSION)])
    with open_ports("memory", CORPUS, SEED, "en", retrieval="hybrid", embeddings=path) as ports:
        assert isinstance(ports, HybridPorts)
        assert ports.has_vectors("CA-ON") and not ports.has_vectors("CA-BC")


def test_the_deployed_page_wraps_only_when_switched_on(monkeypatch):
    from jurisengine.web.deployed import postgres_parts

    monkeypatch.delenv("JRAG_RETRIEVAL", raising=False)
    assert not isinstance(postgres_parts(object())[0], HybridPorts)
    monkeypatch.setenv("JRAG_RETRIEVAL", "hybrid")
    assert isinstance(postgres_parts(object())[0], HybridPorts)


# --- verifier pass 1 on #203 ---------------------------------------------------------------

def test_embeddings_with_the_postgres_adapter_is_an_input_error(tmp_path, monkeypatch):
    monkeypatch.setenv("JRAG_DATABASE_URL", "postgresql://example.invalid/db")
    with pytest.raises(ValueError, match="--embeddings"):
        with open_ports("postgres", None, SEED, "en", embeddings=tmp_path / "v.jsonl"):
            pass


def test_keyword_retrieval_does_not_read_the_vectors_file(tmp_path):
    with open_ports("memory", CORPUS, SEED, "en", embeddings=tmp_path / "missing.jsonl") as ports:
        assert isinstance(ports, MemoryPorts)
