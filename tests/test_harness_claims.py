"""Splitting an extractive answer into claims (DESIGN 6.4, D3)."""
from jurisengine.harness.claims import split_claims

# Generated on 13 Nov 2026 with: python -m jurisengine.service.cli ask --fixtures data/corpus
# --seed data/seed --jurisdiction CA-ON --as-of 2026-11-12
# "I worked 46 hours this week. How many hours of overtime am I owed?"
REAL_TEXT = (
    "Under the law of CA-ON in force on 2026-11-12, the relevant provisions are:\n"
    'ESA 2000, s. 22(1): "Subject to subsection (1.1), an employer shall pay an employee overtime '
    "pay of at least one and one-half times his or her regular rate for each hour of work in excess "
    "of 44 hours in each work week or, if another threshold is prescribed, that prescribed threshold. "
    '2000, c. 41, s. 22 (1); 2011, c. 1, Sched. 7, s. 1; 2017, c. 22, Sched. 1, s. 13 (1)."\n'
    'ESA 2000, s. 22(7): "The employee may be compensated for overtime hours by receiving one and '
    "one-half hours of paid time off work for each hour of overtime worked instead of overtime pay "
    'if,"\n'
    'ESA 2000, s. 31: "If an employee receives premium pay for working on a public holiday, the hours '
    "worked shall not be taken into consideration in calculating overtime pay to which the employee "
    'may be entitled. 2000, c. 41, s. 31."\n'
    "This quotes the statute and is not legal advice; it is not an official version of the law.")
REAL_CITATIONS = [
    {"section_id": "on-esa-2000:s22(1)", "citation": "ESA 2000, s. 22(1)"},
    {"section_id": "on-esa-2000:s22(7)", "citation": "ESA 2000, s. 22(7)"},
    {"section_id": "on-esa-2000:s31", "citation": "ESA 2000, s. 31"},
]


def real_answer():
    return {"status": "answer", "jurisdiction": "CA-ON", "text": REAL_TEXT,
            "citations": REAL_CITATIONS}


def test_real_answer_has_a_lead_and_three_quote_claims():
    claims = split_claims(real_answer())
    assert [c.kind for c in claims] == ["lead", "quote", "quote", "quote"]
    assert [c.index for c in claims] == [0, 1, 2, 3]
    lead = claims[0]
    assert (lead.jurisdiction, lead.as_of) == ("CA-ON", "2026-11-12")
    assert [c.section_id for c in claims[1:]] == [c["section_id"] for c in REAL_CITATIONS]
    assert claims[3].span.startswith("If an employee receives premium pay")
    assert claims[2].span.endswith("instead of overtime pay if,")


def test_disclaimer_is_not_a_claim():
    claims = split_claims(real_answer())
    assert not any("not legal advice" in c.line for c in claims)


def test_refusal_has_no_claims():
    assert split_claims({"status": "refusal", "text": REAL_TEXT, "citations": REAL_CITATIONS}) == []


def test_quote_line_of_an_uncited_label_is_not_a_claim():
    response = real_answer() | {"citations": REAL_CITATIONS[:1]}
    assert [c.kind for c in split_claims(response)] == ["lead", "quote"]
