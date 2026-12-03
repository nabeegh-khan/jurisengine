"""Embeddings through OpenRouter for hybrid retrieval (DESIGN 5.33): one pinned model and
provider, float vectors of DIMENSION, the key from the environment only and only in the
Authorization header. Any failure is EmbeddingError, which the hybrid step turns into
keyword-only retrieval with the reason in the trace."""
import math
import os
from collections import OrderedDict
from collections.abc import Callable

from .llm_client import ApiError, headers, http_transport

URL = "https://openrouter.ai/api/v1/embeddings"
MODEL = "openai/text-embedding-3-small"
PROVIDER = "openai"
DIMENSION = 1536
TIMEOUT_S = 10
KEY_ENV = "OPENROUTER_API_KEY"
CACHE_SIZE = 1024  # distinct question texts kept per process (about 50 KB each)


class EmbeddingError(RuntimeError):
    """No usable vectors: a failed call or a reply without one vector of DIMENSION per input."""


def request_body(texts: list[str]) -> dict:
    return {"model": MODEL, "input": list(texts), "encoding_format": "float",
            "provider": {"order": [PROVIDER], "allow_fallbacks": False}}


class OpenRouterEmbedder:
    """texts -> one vector per text, in input order."""

    def __init__(self, key: str, transport: Callable = http_transport):
        self._key = key
        self._transport = transport

    def __call__(self, texts: list[str]) -> list[list[float]]:
        try:
            body = self._transport(request_body(texts), headers(self._key), TIMEOUT_S, URL)
        except ApiError as error:
            raise EmbeddingError(str(error)) from None  # the transport's message never holds the key
        return _vectors(body, len(texts))


class CachedQueryEmbedder:
    """One vector per exact question text (DESIGN 5.33, determinism), for the CACHE_SIZE most
    recently used texts, so distinct questions cannot grow the process without limit."""

    def __init__(self, embed: Callable[[list[str]], list[list[float]]], size: int = CACHE_SIZE):
        self._embed = embed
        self._size = size
        self._cache: OrderedDict[str, list[float]] = OrderedDict()

    def vector(self, text: str) -> list[float]:
        if text in self._cache:
            self._cache.move_to_end(text)
            return self._cache[text]
        vector = self._embed([text])[0]
        self._cache[text] = vector
        if len(self._cache) > self._size:
            self._cache.popitem(last=False)
        return vector


def from_env() -> CachedQueryEmbedder | None:
    """The cached embedder when OPENROUTER_API_KEY is set; None otherwise (reason `no_key`)."""
    key = os.environ.get(KEY_ENV)
    return CachedQueryEmbedder(OpenRouterEmbedder(key)) if key else None


def _vectors(body, count: int) -> list[list[float]]:
    try:
        rows = sorted(body["data"], key=lambda row: row["index"])
        vectors = [[float(x) for x in row["embedding"]] for row in rows]
    except (KeyError, TypeError, ValueError, OverflowError):
        raise EmbeddingError("reply without embeddings") from None
    if not all(math.isfinite(x) for v in vectors for x in v):
        raise EmbeddingError("reply with a number that is not finite")
    if len(vectors) != count or any(len(v) != DIMENSION for v in vectors):
        raise EmbeddingError("reply with the wrong number or size of vectors")
    return vectors
