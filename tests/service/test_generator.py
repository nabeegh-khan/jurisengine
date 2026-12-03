"""Extractive generation (DESIGN D9) and locale strings (D5)."""
from datetime import date

from jurisengine.service.generator import Retrieved, extractive_answer
from jurisengine.service.locale import load_locale, refusal_text

EN = load_locale("en")
HITS = [
    Retrieved("on-esa-2000:s22(1)", "ESA 2000, s. 22(1)", "Pay overtime after 44 hours.", 0.9),
    Retrieved("on-esa-2000:s22(2)", "ESA 2000, s. 22(2)", "Hours may be averaged.", 0.5),
    Retrieved("on-esa-2000:s17(1)", "ESA 2000, s. 17(1)", "No more than 8 hours a day.", 0.2),
]


def test_answer_quotes_top_hits_and_cites_exactly_them():
    draft = extractive_answer(HITS, "CA-ON", date(2026, 11, 12), EN, top_k=2)
    assert draft.cited_ids == ["on-esa-2000:s22(1)", "on-esa-2000:s22(2)"]
    assert "ESA 2000, s. 22(1)" in draft.text and "Pay overtime after 44 hours." in draft.text
    assert "s. 17(1)" not in draft.text
    assert "2026-11-12" in draft.text


def test_answer_with_no_hits_cites_nothing():
    draft = extractive_answer([], "CA-ON", date(2026, 11, 12), EN)
    assert draft.cited_ids == [] and draft.text == ""


def test_every_reason_code_has_refusal_text():
    codes = ["NO_SUPPORT", "NOT_APPLICABLE", "NOT_IN_FORCE", "CITATION_INVALID",
             "JURISDICTION_UNRESOLVED", "NOT_COVERED", "OUTSIDE_CONSOLIDATION"]
    for code in codes:
        assert refusal_text(EN, code).strip()


def test_answer_text_carries_the_not_legal_advice_line():
    draft = extractive_answer(HITS[:1], "CA-ON", date(2026, 11, 12), EN)
    assert EN["answer.disclaimer"] in draft.text
