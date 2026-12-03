"""Section-level parser (DESIGN D2, section 3.4)."""
from pathlib import Path

import pytest

from jurisengine.parser import ParseError, parse_fixture

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture
def sample():
    return parse_fixture((FIXTURES / "sample_act.txt").read_text(encoding="utf-8"))


def by_id(doc):
    return {p.id: p for p in doc.provisions}


def test_header_becomes_instrument(sample):
    inst = sample.instrument
    assert (inst.id, inst.jurisdiction, inst.short_cite, inst.kind) == (
        "test-act", "CA-ON", "SWHA", "statute")
    assert str(inst.consolidation_date) == "2026-01-01"


def test_header_carries_the_scope_rule(sample):
    inst = sample.instrument
    assert (inst.scope_rule, inst.scope_citation, inst.scope_url) == (
        "work_location", "SWHA, s. 1", "https://example.org/sample-act#s1")


def test_scope_rule_must_be_a_code():
    text = _header(scope_rule=True) + "@scope_rule Work Location\n1 Text.\n"
    with pytest.raises(ParseError, match="scope_rule"):
        parse_fixture(text)


def test_header_carries_source_and_licence_record(sample):
    inst = sample.instrument
    assert (inst.source_url, inst.licence, str(inst.read_date), inst.read_method) == (
        "https://example.org/sample-act", "test fixture, no licence needed",
        "2026-11-12", "hand-written fixture")


def test_ids_follow_statutory_structure_in_order(sample):
    assert [p.id for p in sample.provisions] == [
        "test-act:s1",
        "test-act:s2", "test-act:s2(1)", "test-act:s2(1.1)",
        "test-act:s2(2)", "test-act:s2(2)(a)", "test-act:s2(2)(b)",
        "test-act:s2.1",
        "test-act:s3", "test-act:s3(1)",
        *[f"test-act:s3(1)({c})" for c in "abcdefgh"],
        "test-act:s3(1)(i)", "test-act:s3(1)(j)",
    ]


def test_citation_is_short_cite_plus_path(sample):
    assert by_id(sample)["test-act:s2(2)(a)"].citation == "SWHA, s. 2(2)(a)"


def test_parent_and_level(sample):
    p = by_id(sample)
    assert (p["test-act:s2"].parent_id, p["test-act:s2"].level) == (None, "section")
    assert (p["test-act:s2(1)"].parent_id, p["test-act:s2(1)"].level) == ("test-act:s2", "subsection")
    assert (p["test-act:s2(2)(a)"].parent_id, p["test-act:s2(2)(a)"].level) == ("test-act:s2(2)", "clause")


def test_continuation_lines_join_the_open_provision(sample):
    assert by_id(sample)["test-act:s2(1)"].text == (
        "An employer shall pay overtime after the threshold "
        "in subsection (2), subject to clause (3) (b).")


def test_roman_subclauses_stay_in_their_clause(sample):
    text = by_id(sample)["test-act:s2(2)(b)"].text
    assert text == "for daily work, being, (i) the first period, or (ii) the second period."


def test_letter_after_h_is_a_clause_not_a_subclause(sample):
    assert by_id(sample)["test-act:s3(1)(i)"].text == "clause eye, not a subclause;"


def test_headings_are_not_provision_text(sample):
    assert all("PART" not in p.text for p in sample.provisions)


def test_section_with_inline_first_subsection_has_empty_own_text(sample):
    assert by_id(sample)["test-act:s2"].text == ""


def test_in_force_from_defaults_from_header(sample):
    assert {str(p.in_force_from) for p in sample.provisions} == {"2020-01-01"}


def _header(**drop):
    lines = {
        "instrument": "x-act", "jurisdiction": "CA-QC", "title": "X",
        "short_cite": "XA", "kind": "statute",
        "consolidation_date": "2026-01-01", "in_force_from": "2020-01-01",
        "source_url": "https://example.org/x", "licence": "none",
        "read_date": "2026-11-12", "read_method": "fixture",
        "scope_rule": "work_location", "scope_citation": "XA, s. 1",
        "scope_url": "https://example.org/x#s1",
    }
    return "".join(f"@{k} {v}\n" for k, v in lines.items() if k not in drop)


def test_missing_header_field_is_rejected():
    with pytest.raises(ParseError, match="short_cite"):
        parse_fixture(_header(short_cite=True) + "1 Text.\n")


def test_subsection_before_any_section_is_rejected():
    with pytest.raises(ParseError, match="line 15"):
        parse_fixture(_header() + "(1) Orphan.\n")


def test_duplicate_id_is_rejected():
    with pytest.raises(ParseError, match="x-act:s1"):
        parse_fixture(_header() + "1 One.\n1 Again.\n")


def test_unknown_kind_is_rejected():
    with pytest.raises(ParseError, match="kind"):
        parse_fixture(_header(kind=True) + "@kind treaty\n1 Text.\n")


def test_bad_date_is_rejected():
    text = _header(in_force_from=True) + "@in_force_from 2020-13-01\n1 Text.\n"
    with pytest.raises(ParseError, match="in_force_from"):
        parse_fixture(text)


def test_clause_directly_under_section_and_inserted_clause():
    doc = parse_fixture(_header() + "4 An employer shall,\n(a) pay;\n(a.1) record;\n(b) report.\n")
    assert [p.id for p in doc.provisions] == [
        "x-act:s4", "x-act:s4(a)", "x-act:s4(a.1)", "x-act:s4(b)"]
    assert doc.provisions[2].parent_id == "x-act:s4"


def test_unindented_line_without_marker_is_rejected():
    with pytest.raises(ParseError, match="line 16: no provision marker"):
        parse_fixture(_header() + "1 Text that wraps\nonto an unindented line.\n")


def test_roman_marker_with_no_open_clause_is_rejected():
    with pytest.raises(ParseError, match=r"unexpected marker \(ii\)"):
        parse_fixture(_header() + "1 (1) Text.\n(ii) stray.\n")


def test_provisions_carry_their_part_heading(sample):
    p = by_id(sample)
    assert p["test-act:s1"].heading == "PART I HOURS"
    assert p["test-act:s2(2)(b)"].heading == "PART I HOURS"
    assert p["test-act:s3(1)(j)"].heading == "PART II CLAUSES PAST H"


def test_provisions_before_any_heading_have_none():
    doc = parse_fixture(_header() + "1 No heading yet.\n# PART I\n2 Under part one.\n")
    assert [p.heading for p in doc.provisions] == [None, "PART I"]


def test_i_after_h_is_a_subclause_when_ii_follows():
    body = "5 (1) Run,\n" + "".join(f"({c}) c{c};\n" for c in "abcdefgh") + "(i) first sub,\n(ii) second sub.\n(i) clause eye.\n"
    doc = parse_fixture(_header() + body)
    p = by_id(doc)
    assert p["x-act:s5(1)(h)"].text == "ch; (i) first sub, (ii) second sub."
    assert p["x-act:s5(1)(i)"].text == "clause eye."


LETTERS = "abcdefghijklmnopqrstuvwxyz"


def _clauses_to(last):
    return "".join(f"({c}) c{c};\n" for c in LETTERS[: LETTERS.index(last) + 1])


def test_roman_v_continuing_a_subclause_series_stays_a_subclause():
    subs = "(u) cu,\n(i) s1,\n(ii) s2,\n(iii) s3,\n(iv) s4,\n(v) s5.\n"
    body = "6 (1) Run,\n" + _clauses_to("u").replace("(u) cu;\n", subs)
    p = by_id(parse_fixture(_header() + body))
    assert "x-act:s6(1)(v)" not in p
    assert p["x-act:s6(1)(u)"].text.endswith("(iv) s4, (v) s5.")


def test_v_after_clause_u_with_no_subclauses_is_a_clause():
    body = "6 (1) Run,\n" + _clauses_to("u") + "(v) clause vee.\n"
    p = by_id(parse_fixture(_header() + body))
    assert p["x-act:s6(1)(v)"].text == "clause vee."


def test_roman_x_continuing_a_subclause_series_stays_a_subclause():
    romans = ["i", "ii", "iii", "iv", "v", "vi", "vii", "viii", "ix", "x"]
    subs = "(w) cw,\n" + "".join(f"({r}) s{r},\n" for r in romans)
    body = "6 (1) Run,\n" + _clauses_to("w").replace("(w) cw;\n", subs)
    p = by_id(parse_fixture(_header() + body))
    assert "x-act:s6(1)(x)" not in p
    assert p["x-act:s6(1)(w)"].text.endswith("(ix) six, (x) sx,")


def test_roman_value_reads_subtractive_numerals():
    from jurisengine.parser.markers import roman_value
    assert [roman_value(x) for x in ["i", "iv", "v", "ix", "x", "xiv", "xix", "xx"]] == [
        1, 4, 5, 9, 10, 14, 19, 20]


def test_a_lettered_gap_is_an_error_not_a_subclause():
    with pytest.raises(ParseError, match=r"unexpected marker \(d\)"):
        parse_fixture(_header() + "7 (1) Run,\n(a) one;\n(b) two;\n(d) four.\n")


def test_subsections_keep_decimals_at_any_depth():
    doc = parse_fixture(_header() + "8 (2) Two.\n(2.0.1) Inserted twice.\n(7.1.1) Deeper.\n")
    p = by_id(doc)
    assert p["x-act:s8(2.0.1)"].text == "Inserted twice."
    assert p["x-act:s8(7.1.1)"].citation == "XA, s. 8(7.1.1)"


def test_inserted_subclause_stays_in_its_clause():
    body = "9 (1) Run,\n(a) ca,\n(i) s1,\n(ii) s2,\n(ii.1) s2a,\n(iii) s3;\n(b) cb.\n"
    p = by_id(parse_fixture(_header() + body))
    assert p["x-act:s9(1)(a)"].text == "ca, (i) s1, (ii) s2, (ii.1) s2a, (iii) s3;"
    assert p["x-act:s9(1)(b)"].text == "cb."


def test_i_after_h_with_subclauses_opens_clause_i():
    body = ("10 (1) Run,\n" + _clauses_to("g")
            + "(h) ch,\n(i) s1,\n(ii) s2;\n(i) ci,\n(ii) cis;\n")
    p = by_id(parse_fixture(_header() + body))
    assert p["x-act:s10(1)(h)"].text == "ch, (i) s1, (ii) s2;"
    assert p["x-act:s10(1)(i)"].text == "ci, (ii) cis;"


def test_inserted_clause_must_follow_its_own_letter():
    with pytest.raises(ParseError, match=r"unexpected marker \(b\.1\)"):
        parse_fixture(_header() + "1 (1) Run,\n(a) one;\n(b.1) x.\n")


def test_only_a_subsection_marker_may_sit_on_the_section_line():
    doc = parse_fixture(_header() + "1 (repealed)\n23 (a) one;\n")
    p = by_id(doc)
    assert p["x-act:s1"].text == "(repealed)"
    assert p["x-act:s23"].text == "(a) one;"
    assert "x-act:s23(a)" not in p


def test_clause_before_any_section_is_rejected():
    with pytest.raises(ParseError, match="line 15: clause"):
        parse_fixture(_header() + "(a) Orphan.\n")


def test_header_after_first_provision_is_rejected():
    with pytest.raises(ParseError, match="header field after first provision"):
        parse_fixture(_header() + "1 One.\n@title Late\n")


def test_section_numbers_keep_decimals_at_any_depth():
    assert parse_fixture(_header() + "21.1.1 Deep.\n").provisions[0].id == "x-act:s21.1.1"


def test_header_key_may_be_separated_by_a_tab():
    doc = parse_fixture(_header(title=True) + "@title\tTabbed\n1 One.\n")
    assert doc.instrument.title == "Tabbed"


def test_indented_hash_or_at_line_is_a_continuation():
    doc = parse_fixture(_header() + "1 One\n    # not a heading\n    @ not a header\n")
    assert doc.provisions[0].text == "One # not a heading @ not a header"


def test_section_with_direct_clauses_cannot_open_a_subsection():
    with pytest.raises(ParseError, match=r"line 17: section 4 already has clauses"):
        parse_fixture(_header() + "4 Intro,\n(a) x;\n(2) y.\n")


def test_fixture_with_a_byte_order_mark_parses():
    doc = parse_fixture("\ufeff" + _header() + "1 One.\n")
    assert doc.instrument.id == "x-act"
