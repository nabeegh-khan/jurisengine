"""Hybrid retrieval on the in-memory adapter (DESIGN 5.33): D1 before the dense ranking, RRF of
the two rankings, support decided by keyword alone, the pin first, and keyword-only with the
reason in the trace when there is no key, the call fails or there are no vectors."""
from datetime import date
from pathlib import Path

import pytest

from jurisengine.service.embedding import MODEL, EmbeddingError
from jurisengine.service.fusion import rrf
from jurisengine.service.hybrid import HybridPorts
from jurisengine.service.locale import load_locale
from jurisengine.service.memory_ports import TOP_K, MemoryPorts, _Section
from jurisengine.service.pipeline import Request, answer
from jurisengine.service.validator import SectionRef

ROOT = Path(__file__).resolve().parents[2]
AS_OF = date(2026, 11, 12)
QUESTION = "What overtime pay after forty four hours in a work week?"
Q = [1.0, 0.0, 0.0]


def _section(sid, jurisdiction, text, end=None):
    ref = SectionRef(sid, jurisdiction, date(2020, 1, 1), end)
    return _Section(ref, f"T, s. {sid}", text, text)


SECTIONS = [
    _section("on:s1", "CA-ON", "Overtime pay rate after forty four hours in a work week"),
    _section("on:s2", "CA-ON", "Overtime hours agreement in writing for a work week"),
    _section("on:s3", "CA-ON", "Vacation pay and holiday entitlement"),
    _section("on:s4", "CA-ON", "Overtime pay after forty four hours work week", end=date(2021, 1, 1)),
    _section("bc:s1", "CA-BC", "Overtime pay after forty four hours work week"),
]
VECTORS = {  # the out-of-force and the foreign section are exactly the query's vector
    "on:s4": Q, "bc:s1": Q,
    "on:s2": [0.9, 0.1, 0.0], "on:s1": [0.1, 0.9, 0.0], "on:s3": [0.95, 0.0, 0.05],
}


class FakeEmbedder:
    def __init__(self, vector=Q, error=False):
        self.calls, self._vector, self._error = [], vector, error

    def vector(self, text):
        self.calls.append(text)
        if self._error:
            raise EmbeddingError("HTTP 500")
        return self._vector


def _ports(vectors=VECTORS):
    return MemoryPorts(SECTIONS, [], {}, {}, vectors=vectors)


def test_dense_ranking_never_returns_a_foreign_or_out_of_force_section():
    hits = _ports().dense(QUESTION, Q, "CA-ON", AS_OF)
    # on:s3 is close but shares too few words with the question (support rule): not a candidate
    assert [h.section_id for h in hits] == ["on:s2", "on:s1"]


def test_hybrid_hits_are_the_reciprocal_rank_fusion_of_both_rankings():
    plain = _ports()
    keyword = [h.section_id for h in plain.retrieve(QUESTION, "CA-ON", AS_OF)]
    dense = [h.section_id for h in plain.dense(QUESTION, Q, "CA-ON", AS_OF)]
    hybrid = HybridPorts(_ports(), FakeEmbedder())
    hits = hybrid.retrieve(QUESTION, "CA-ON", AS_OF)
    assert [h.section_id for h in hits] == [d for d, _ in rrf([keyword, dense])][:TOP_K]
    assert not {"on:s4", "bc:s1"} & {h.section_id for h in hits}
    assert hybrid.retrieval_note() == {"mode": "hybrid", "model": MODEL, "dense": dense}


def test_a_question_with_no_keyword_support_stays_unsupported_and_no_model_call_is_made():
    embedder = FakeEmbedder()
    hybrid = HybridPorts(_ports(), embedder)
    assert hybrid.retrieve("How many weeks of parental leave?", "CA-ON", AS_OF) == []
    assert embedder.calls == []


@pytest.mark.parametrize("embedder, vectors, reason", [
    (None, VECTORS, "no_key"),
    (FakeEmbedder(error=True), VECTORS, "embedding_error"),
    (FakeEmbedder(), {"bc:s1": Q}, "no_vectors"),  # no Ontario vector stored
])
def test_without_a_dense_ranking_the_keyword_hits_are_served_and_the_reason_is_noted(embedder, vectors, reason):
    keyword = _ports().retrieve(QUESTION, "CA-ON", AS_OF)
    hybrid = HybridPorts(_ports(vectors), embedder)
    assert hybrid.retrieve(QUESTION, "CA-ON", AS_OF) == keyword
    assert hybrid.retrieval_note() == {"mode": "keyword", "reason": reason}


def test_other_ports_methods_are_the_inner_adapters():
    inner = _ports()
    assert HybridPorts(inner, None).lookup("on:s1") == inner.lookup("on:s1")


# --- through the pipeline, on the loaded corpus -------------------------------------------

ON_QUESTION = "I worked 46 hours this week. How much overtime pay do I get?"


@pytest.fixture(scope="module")
def corpus_vectors():
    """A vector for every Ontario provision: the query's vector for one that is not pinned."""
    plain = MemoryPorts.from_files(sorted((ROOT / "data" / "corpus").glob("*.txt")), ROOT / "data" / "seed", "en")
    ids = [s.ref.id for s in plain._sections if s.ref.jurisdiction == "CA-ON"]
    vectors = {sid: [0.0, 1.0, 0.0] for sid in ids}
    vectors["on-esa-2000:s22(2)"] = Q
    return vectors


def _real(vectors):
    return MemoryPorts.from_files(sorted((ROOT / "data" / "corpus").glob("*.txt")), ROOT / "data" / "seed", "en",
                                  vectors=vectors)


def _ask(ports):
    return answer(Request(ON_QUESTION, None, None, "CA-ON", AS_OF), ports, load_locale("en"))


def _step(outcome, name):
    return next(s for s in outcome.trace if s["step"] == name)


def test_the_pinned_cell_sections_stay_first_under_hybrid_retrieval(corpus_vectors):
    outcome = _ask(HybridPorts(_real(corpus_vectors), FakeEmbedder()))
    step = _step(outcome, "retrieve")
    assert outcome.status == "answer"
    assert step["pinned"] and step["retrieval"]["mode"] == "hybrid"
    assert step["retrieval"]["dense"][0] == "on-esa-2000:s22(2)"
    assert [c["section_id"] for c in outcome.citations][:len(step["pinned"])] == step["pinned"]


def test_a_failing_embedder_still_answers_and_the_trace_says_keyword(corpus_vectors):
    keyword = _ask(_real(corpus_vectors))
    outcome = _ask(HybridPorts(_real(corpus_vectors), FakeEmbedder(error=True)))
    assert outcome.status == "answer"
    assert outcome.citations == keyword.citations
    assert _step(outcome, "retrieve")["retrieval"] == {"mode": "keyword", "reason": "embedding_error"}


def test_keyword_only_traces_have_no_retrieval_key(corpus_vectors):
    assert "retrieval" not in _step(_ask(_real(corpus_vectors)), "retrieve")


# --- verifier pass 1 on #203 ---------------------------------------------------------------

@pytest.mark.parametrize("embedder, vectors, reason", [
    (None, VECTORS, "no_key"),
    (FakeEmbedder(), {}, "no_vectors"),
    (FakeEmbedder(), VECTORS, "no_support"),
])
def test_a_question_without_keyword_support_never_claims_a_hybrid_run(embedder, vectors, reason):
    hybrid = HybridPorts(_ports(vectors), embedder)
    assert hybrid.retrieve("How many weeks of parental leave?", "CA-ON", AS_OF) == []
    assert hybrid.retrieval_note() == {"mode": "keyword", "reason": reason}
