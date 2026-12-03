"""Scoring used to tune retrieval on the dev split (DESIGN D9). The harness
(step 6) is the gate; this only answers "did the change help on dev?"."""


def cites_expected(cited: list[str], expected: list[str]) -> bool:
    """A cited ID counts when it equals an expected ID or descends from it ("s57(b)" under "s57")."""
    return any(c == e or c.startswith(e + "(") for c in cited for e in expected)


def outcome_matches(question: dict, response: dict, expected_sections: list[str]) -> bool:
    want = question["expected_reason"] or None
    if response["reason_code"] != want:
        return False
    if (response["jurisdiction"] or "") != (question["jurisdiction"] or ""):
        return False
    if want is None:
        return cites_expected([c["section_id"] for c in response["citations"]], expected_sections)
    return True
