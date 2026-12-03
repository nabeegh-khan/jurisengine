"""Citation validation, DESIGN D3."""
from datetime import date

from jurisengine.service.validator import SectionRef, validate_citations

AS_OF = date(2026, 11, 12)
INDEX = {
    "on-esa-2000:s22(1)": SectionRef("on-esa-2000:s22(1)", "CA-ON", date(2026, 1, 1), None),
    "bc-esa-1996:s40(2)": SectionRef("bc-esa-1996:s40(2)", "CA-BC", date(2026, 11, 3), None),
    "on-esa-2000:s99(9)": SectionRef("on-esa-2000:s99(9)", "CA-ON", date(2026, 1, 1), date(2026, 6, 1)),
}
RETRIEVED = {"on-esa-2000:s22(1)", "bc-esa-1996:s40(2)", "on-esa-2000:s99(9)"}


def check(cited, jurisdiction="CA-ON", retrieved=RETRIEVED):
    return validate_citations(cited, retrieved, INDEX.get, jurisdiction, AS_OF)


def test_valid_citation_passes():
    assert check(["on-esa-2000:s22(1)"]) == []


def test_unknown_id_fails():
    assert check(["on-esa-2000:s22(7)"]) == [("on-esa-2000:s22(7)", "not_retrieved")]


def test_id_that_does_not_resolve_fails_even_if_retrieved():
    assert check(["on-esa-2000:s1(1)"], retrieved=RETRIEVED | {"on-esa-2000:s1(1)"}) == [
        ("on-esa-2000:s1(1)", "unknown_section")]


def test_other_jurisdiction_fails_as_contamination():
    assert check(["bc-esa-1996:s40(2)"]) == [("bc-esa-1996:s40(2)", "wrong_jurisdiction")]


def test_section_not_in_force_on_as_of_date_fails():
    assert check(["on-esa-2000:s99(9)"]) == [("on-esa-2000:s99(9)", "not_in_force")]


def test_answer_with_no_citation_fails():
    assert check([]) == [("", "no_citation")]


def test_every_failure_is_reported_in_order():
    assert check(["bc-esa-1996:s40(2)", "on-esa-2000:s22(1)", "x:s1"]) == [
        ("bc-esa-1996:s40(2)", "wrong_jurisdiction"), ("x:s1", "not_retrieved")]
