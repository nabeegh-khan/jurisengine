"""Hybrid retrieval (DESIGN 5.33): a Ports wrapper whose `retrieve` fuses the inner adapter's
full-text hits with its dense hits by reciprocal rank fusion. Both rankings run inside the D1
filter (the adapters' own WHERE); support is decided by the keyword hits alone. With no key or no
stored vectors for the jurisdiction (checked first), no keyword support, or a failed embedding call,
the keyword hits are served unchanged and no dense ranking runs. `retrieval_note()` says which
happened (`hybrid` only when a dense ranking ran), for the retrieve step of the trace."""
from .embedding import MODEL, EmbeddingError
from .fusion import rrf
from .generator import Retrieved
from .memory_ports import MIN_SCORE, TOP_K


class HybridPorts:
    def __init__(self, inner, embedder):
        self._inner = inner
        self._embedder = embedder  # has .vector(text); None when no key is configured
        self._note: dict = {}

    def __getattr__(self, name):  # every other Ports method is the inner adapter's
        return getattr(self._inner, name)

    def retrieval_note(self) -> dict:
        return dict(self._note)

    def retrieve(self, question, jurisdiction, as_of, needed=MIN_SCORE) -> list[Retrieved]:
        keyword = self._inner.retrieve(question, jurisdiction, as_of, needed=needed)
        reason = self._unavailable(jurisdiction)
        if reason is None and not keyword:  # support is keyword's decision; no model call for a refusal
            reason = "no_support"
        vector = None
        if reason is None:
            vector, reason = self._query_vector(question)
        if vector is None:
            self._note = {"mode": "keyword", "reason": reason}
            return keyword
        dense = self._inner.dense(question, vector, jurisdiction, as_of, needed=needed)
        self._note = {"mode": "hybrid", "model": MODEL, "dense": [h.section_id for h in dense]}
        return _fused(keyword, dense)

    def _unavailable(self, jurisdiction) -> str | None:
        if self._embedder is None:
            return "no_key"
        if not self._inner.has_vectors(jurisdiction):
            return "no_vectors"
        return None

    def _query_vector(self, question) -> tuple[list[float] | None, str | None]:
        """(vector, None), or (None, "embedding_error")."""
        try:
            return self._embedder.vector(question), None
        except EmbeddingError:
            return None, "embedding_error"


def _fused(keyword: list[Retrieved], dense: list[Retrieved]) -> list[Retrieved]:
    by_id = {h.section_id: h for h in dense} | {h.section_id: h for h in keyword}
    fused = rrf([[h.section_id for h in keyword], [h.section_id for h in dense]])
    return [Retrieved(sid, by_id[sid].citation, by_id[sid].text, round(score, 6))
            for sid, score in fused[:TOP_K]]
