"""Review #38 B6: numbers in the answer text must come from the cited sections (DESIGN D3)."""
from jurisengine.grounding import claimed_numbers, ungrounded_numbers
from jurisengine.service.validator import validate_numbers

S22 = "Subject to subsection (3), an employer shall pay overtime for each hour worked in excess of 44 hours in each work week."
LABELS = ["ESA 2000, s. 22(1)", "on-esa-2000:s22(1)"]


def test_a_number_from_another_jurisdiction_is_refused():
    text = "Under the law of CA-ON in force on 2026-11-12: ESA 2000, s. 22(1): overtime after 40 hours."
    assert validate_numbers(text, LABELS, [S22]) == [("", "ungrounded_number:40")]


def test_the_extractive_quote_passes():
    text = f'Under the law of CA-ON in force on 2026-11-12: ESA 2000, s. 22(1): "{S22}"'
    assert validate_numbers(text, LABELS, [S22]) == []


def test_labels_and_iso_dates_are_not_claims():
    text = "ESA 2000, s. 22(1) on-esa-2000:s22(1) as of 2026-11-12"
    assert claimed_numbers(text, LABELS) == []


def test_longest_label_is_removed_first():
    # "s. 2" must not eat part of "s. 22(1)" and leave "2(1)" behind as a claim.
    assert claimed_numbers("see ESA 2000, s. 22(1)", ["ESA 2000, s. 2", "ESA 2000, s. 22(1)"]) == []


def test_a_number_found_in_any_cited_section_is_grounded():
    assert ungrounded_numbers("1.5 times and 44 hours", [], ["one and one-half (1.5) times", S22]) == []


def test_each_ungrounded_number_is_reported_once_in_order():
    assert ungrounded_numbers("40 then 8 then 40", [], [S22]) == ["40", "8"]


def test_the_harness_metric_and_the_validator_agree():
    # One rule for the gate and the measurement (DESIGN D3): pin it.
    from jurisengine.harness.context import Result
    from jurisengine.harness.scored import _grounded

    class Ctx:
        sections = {"on-esa-2000:s22(1)": {"text": S22}}

    for text in ("ESA 2000, s. 22(1): overtime after 40 hours.", f"ESA 2000, s. 22(1): {S22}"):
        response = {"text": text, "citations": [{"section_id": "on-esa-2000:s22(1)", "citation": "ESA 2000, s. 22(1)"}]}
        result = Result({"id": "q"}, response, None)
        assert _grounded(Ctx(), result) == (validate_numbers(text, LABELS, [S22]) == [])


def test_a_decimal_is_one_number():
    # "1.5" is not grounded by a section that has 1 and 5 but not 1.5.
    assert ungrounded_numbers("1.5 times", [], ["section 1, clause 5"]) == ["1.5"]

