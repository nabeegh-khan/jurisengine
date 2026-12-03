"""Reciprocal rank fusion (DESIGN 5.33; Cormack, Clarke and Buettcher, SIGIR 2009): each list adds
1 / (K + rank) for every ID it holds, rank from 1; untuned, no weights."""

K = 60  # the paper's constant, "fixed during a pilot investigation and not altered"


def rrf(rankings: list[list[str]], k: int = K) -> list[tuple[str, float]]:
    """(ID, fused score) by score descending, equal scores by ID in byte order. An ID repeated
    within one list counts once: repeats are dropped before ranks are counted."""
    scores: dict[str, float] = {}
    for ranking in rankings:
        for rank, doc in enumerate(dict.fromkeys(ranking), start=1):
            scores[doc] = scores.get(doc, 0.0) + 1.0 / (k + rank)
    return sorted(scores.items(), key=lambda p: (-p[1], p[0].encode()))
