"""Parser rules from issue #16 (DESIGN 3.4)."""
import pytest

from jurisengine.parser import ParseError, parse_fixture
from test_parser import _header


def test_inserted_clause_suffix_must_increase():
    with pytest.raises(ParseError, match=r"unexpected marker \(a\.1\)"):
        parse_fixture(_header() + "1 (1) Run,\n(a) one;\n(a.2) two;\n(a.1) late.\n")


def test_inserted_clauses_in_order_parse():
    doc = parse_fixture(_header() + "1 (1) Run,\n(a) one;\n(a.1) two;\n(a.2) three;\n(b) four.\n")
    assert [p.id for p in doc.provisions][-4:] == [
        "x-act:s1(1)(a)", "x-act:s1(1)(a.1)", "x-act:s1(1)(a.2)", "x-act:s1(1)(b)"]


def test_space_after_at_is_an_error():
    text = _header().replace("@title X", "@ title X")
    with pytest.raises(ParseError, match="line 3: '@' must be followed directly"):
        parse_fixture(text + "1 One.\n")


def test_provision_with_no_text_and_no_children_is_an_error():
    with pytest.raises(ParseError, match=r"x-act:s1\(1\) has no text and no provisions under it"):
        parse_fixture(_header() + "1 (1)\n(2) Two.\n")


def test_section_whose_wording_is_all_in_subsections_parses():
    doc = parse_fixture(_header() + "1 (1) One.\n(2) Two.\n")
    by_id = {p.id: p for p in doc.provisions}
    assert by_id["x-act:s1"].text == "" and by_id["x-act:s1(1)"].text == "One."


def test_leading_zero_suffixes_sort_before_one():
    # BC ESA s. 127(2) inserts (b.01) and (b.02) between (b) and (b.1).
    doc = parse_fixture(_header() + "1 (1) Run,\n(a) one;\n(b) two;\n(b.01) x;\n(b.02) y;\n"
                        "(b.1) z;\n(c) end.\n")
    assert [p.number for p in doc.provisions if p.level == "clause"] == [
        "a", "b", "b.01", "b.02", "b.1", "c"]


def test_tenth_insert_follows_the_ninth():
    doc = parse_fixture(_header() + "1 (1) Run,\n(a) one;\n(a.9) x;\n(a.10) y.\n")
    assert doc.provisions[-1].number == "a.10"


def test_two_digit_suffix_between_one_and_two_follows_alberta():
    # Alberta Employment Standards Code s. 138(1) inserts (d.11) between (d.1) and (d.2).
    doc = parse_fixture(_header() + "1 (1) Run,\n(a) one;\n(a.1) x;\n(a.11) y;\n(a.2) z;\n(b) end.\n")
    assert [p.number for p in doc.provisions if p.level == "clause"] == ["a", "a.1", "a.11", "a.2", "b"]


@pytest.mark.parametrize("first, second", [("a.2", "a.1"), ("a.2", "a.11"), ("a.2", "a.10"), ("a.1", "a.10")])
def test_a_lower_suffix_after_a_higher_one_is_still_an_error(first, second):
    with pytest.raises(ParseError):
        parse_fixture(_header() + f"1 (1) Run,\n(a) one;\n({first}) x;\n({second}) y.\n")


def test_inserted_subclause_out_of_order_is_an_error():
    # Clause (i.2) is open; (i.1) cannot be its subclause and cannot follow it as a clause.
    clauses = "".join(f"({c}) {c};\n" for c in "abcdefgh")
    with pytest.raises(ParseError, match=r"unexpected marker \(i\.1\)"):
        parse_fixture(_header() + "1 (1) Run,\n" + clauses + "(i) one;\n(i.2) two;\n(i.1) late.\n")


def test_inserted_subclause_after_its_base_stays_a_subclause():
    doc = parse_fixture(_header() + "1 (1) Run,\n(a) one:\n(i) x;\n(ii) y;\n(ii.1) z;\n(iii) w.\n")
    assert doc.provisions[-1].text == "one: (i) x; (ii) y; (ii.1) z; (iii) w."
