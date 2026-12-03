"""Dev-split scoring (DESIGN D9): outcome matches, and answers cite an expected section or a descendant."""
from jurisengine.service.score import cites_expected, outcome_matches


def test_descendant_citation_matches_its_expected_section():
    assert cites_expected(["on-esa-2000:s57(b)"], ["on-esa-2000:s57"])
    assert cites_expected(["on-esa-2000:s22(1)"], ["on-esa-2000:s22(1)"])
    assert not cites_expected(["on-esa-2000:s22.1"], ["on-esa-2000:s22"])
    assert not cites_expected([], ["on-esa-2000:s22(1)"])


def test_outcome_matches_reason_jurisdiction_and_citation():
    q = {"expected_reason": "", "jurisdiction": "CA-ON"}
    answer = {"reason_code": None, "jurisdiction": "CA-ON", "citations": [{"section_id": "on-esa-2000:s22(1)"}]}
    assert outcome_matches(q, answer, ["on-esa-2000:s22(1)"])
    assert not outcome_matches(q, {**answer, "citations": [{"section_id": "on-esa-2000:s22(7)"}]},
                               ["on-esa-2000:s22(1)"])
    refusal_q = {"expected_reason": "NOT_COVERED", "jurisdiction": "CA-QC"}
    assert outcome_matches(refusal_q, {"reason_code": "NOT_COVERED", "jurisdiction": "CA-QC", "citations": []}, [])
