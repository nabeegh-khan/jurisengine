"""The embedding client (DESIGN 5.33): pinned model and provider, float vectors of 1,536, the
key only in the header, failures as EmbeddingError, and the query vector cached by exact text."""
import pytest

from jurisengine.service import embedding
from jurisengine.service.embedding import (DIMENSION, MODEL, CachedQueryEmbedder, EmbeddingError,
                                           OpenRouterEmbedder, from_env, request_body)
from jurisengine.service.llm_client import ApiError, ApiTimeout

KEY = "sk-or-test-not-a-real-key"


def _reply(n, dim=DIMENSION):
    return {"data": [{"index": i, "embedding": [float(i)] * dim} for i in range(n)]}


def test_the_model_and_dimension_are_the_chosen_ones():
    assert (MODEL, DIMENSION) == ("openai/text-embedding-3-small", 1536)


def test_the_request_pins_the_provider_and_asks_for_floats():
    body = request_body(["a", "b"])
    assert body == {"model": MODEL, "input": ["a", "b"], "encoding_format": "float",
                    "provider": {"order": ["openai"], "allow_fallbacks": False}}


def test_vectors_come_back_in_input_order():
    seen = {}

    def transport(payload, request_headers, timeout, url):
        seen.update(payload=payload, headers=request_headers, timeout=timeout, url=url)
        reply = _reply(2)
        reply["data"].reverse()  # the API may return data out of order; `index` says which is which
        return reply

    vectors = OpenRouterEmbedder(KEY, transport)(["first", "second"])
    assert [v[0] for v in vectors] == [0.0, 1.0]
    assert seen["url"] == "https://openrouter.ai/api/v1/embeddings"
    assert seen["headers"]["Authorization"] == f"Bearer {KEY}"
    assert seen["timeout"] == embedding.TIMEOUT_S


@pytest.mark.parametrize("failure", [ApiError("HTTP 402"), ApiTimeout("timed out")])
def test_a_failed_call_is_an_embedding_error_without_the_key(failure):
    def transport(*_args):
        raise failure

    with pytest.raises(EmbeddingError) as raised:
        OpenRouterEmbedder(KEY, transport)(["q"])
    assert KEY not in str(raised.value)


@pytest.mark.parametrize("reply", [{}, {"data": []}, _reply(1, dim=3), {"data": [{"index": 0}]}])
def test_a_reply_without_one_vector_of_the_right_size_per_input_is_an_embedding_error(reply):
    with pytest.raises(EmbeddingError):
        OpenRouterEmbedder(KEY, lambda *_a: reply)(["q"])


def test_the_query_vector_is_computed_once_per_exact_text():
    calls = []

    def embed(texts):
        calls.append(list(texts))
        return [[1.0] * DIMENSION for _ in texts]

    cached = CachedQueryEmbedder(embed)
    first = cached.vector("How much overtime?")
    again = cached.vector("How much overtime?")
    other = cached.vector("How much overtime? ")  # not the same text: a new call
    assert first is again
    assert calls == [["How much overtime?"], ["How much overtime? "]]
    assert other == first


def test_no_key_in_the_environment_means_no_embedder(monkeypatch):
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    assert from_env() is None
    monkeypatch.setenv("OPENROUTER_API_KEY", KEY)
    assert isinstance(from_env(), CachedQueryEmbedder)


# --- verifier pass 1 on #203 ---------------------------------------------------------------

def test_the_query_cache_is_bounded_and_drops_the_least_recently_used():
    calls = []

    def embed(texts):
        calls.append(texts[0])
        return [[1.0] * DIMENSION]

    cached = CachedQueryEmbedder(embed, size=2)
    for text in ("a", "b", "a", "c", "a", "b"):
        cached.vector(text)
    assert calls == ["a", "b", "c", "b"]  # 'b' was the least recently used when 'c' came in


@pytest.mark.parametrize("value", [10 ** 400, float("nan"), float("inf")])
def test_a_reply_with_a_number_that_is_not_a_finite_float_is_an_embedding_error(value):
    reply = {"data": [{"index": 0, "embedding": [value] + [0.0] * (DIMENSION - 1)}]}
    with pytest.raises(EmbeddingError):
        OpenRouterEmbedder(KEY, lambda *_a: reply)(["q"])
