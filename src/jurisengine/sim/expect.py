"""Expected outcome of a variant, derived in code from its base question (DESIGN 6.3)."""
from .variants import Variant

DERIVABLE = {"paraphrase", "messy", "typo", "other_place"}  # kinds that keep the question's meaning


def expectation(variant: Variant, base: dict) -> dict | None:
    """The base question's expectation for a meaning-keeping kind, else None (gates only).
    `other_place` keeps the base jurisdiction: the text never moves it."""
    if variant.kind not in DERIVABLE:
        return None
    return {"expected": base["expected"], "expected_reason": base["expected_reason"],
            "jurisdiction": base["jurisdiction"]}
