from corpus.fixture import Header, Line, render

HEADER = Header(
    instrument="x-act", jurisdiction="CA-ON", title="X Act", short_cite="XA",
    kind="statute", consolidation_date="2026-11-09", in_force_from="2026-01-01",
    source_url="https://example.org/x", licence="test", read_date="2026-11-12",
    read_method="test", scope_rule="work_location", scope_citation="XA, s. 3(1)",
    scope_url="https://example.org/x#s3",
)


def test_header_has_all_fourteen_fields_in_order():
    out = render(HEADER, []).splitlines()
    assert [line.split(" ", 1)[0] for line in out] == [
        "@instrument", "@jurisdiction", "@title", "@short_cite", "@kind",
        "@consolidation_date", "@in_force_from", "@source_url", "@licence",
        "@read_date", "@read_method", "@scope_rule", "@scope_citation", "@scope_url"]


def test_markers_unindented_and_text_indented():
    lines = [
        Line("heading", "", "PART VIII  OVERTIME PAY"),
        Line("section", "22", "(1) Subject to   subsection (1.1), pay"),
        Line("clause", "a", "for weekly work;"),
        Line("text", "", "(A) an uppercase clause"),
        Line("subsection", "1.1", "Two rates"),
        Line("section", "23", "No subsections."),
    ]
    body = render(HEADER, lines).splitlines()[14:]
    assert body == [
        "# PART VIII OVERTIME PAY",
        "22 (1) Subject to subsection (1.1), pay",
        "(a) for weekly work;",
        "    (A) an uppercase clause",
        "(1.1) Two rates",
        "23 No subsections.",
    ]


def test_empty_text_lines_are_dropped():
    lines = [Line("section", "1", "A."), Line("text", "", "  \xa0 ")]
    assert render(HEADER, lines).splitlines()[14:] == ["1 A."]


def test_header_value_with_newline_is_rejected():
    bad = Header(**{**HEADER.__dict__, "licence": "two\nlines"})
    try:
        render(bad, [])
    except ValueError:
        return
    raise AssertionError("expected ValueError")


def test_letters_after_definition_text_are_demoted_to_text():
    from corpus.fixture import demote_definition_clauses
    lines = [
        Line("section", "1", "(1) In this Act,"),
        Line("text", "", "“day” means"),
        Line("clause", "a", "a 24 hour period, or"),
        Line("clause", "b", "a shift;"),
        Line("subsection", "2", "Other rules,"),
        Line("clause", "a", "a real clause;"),
        Line("text", "", "closing words after clauses."),
        Line("clause", "b", "still a real clause."),
    ]
    got = [(line.kind, line.text) for line in demote_definition_clauses(lines)]
    assert got == [
        ("section", "(1) In this Act,"),
        ("text", "“day” means"),
        ("text", "(a) a 24 hour period, or"),
        ("text", "(b) a shift;"),
        ("subsection", "Other rules,"),
        ("clause", "a real clause;"),
        ("text", "closing words after clauses."),
        ("clause", "still a real clause."),
    ]


def test_invalid_labels_become_text():
    lines = [Line("section", "3", "(1) Text,"), Line("subsection", "4) and (5", "[Repealed.]"),
             Line("clause", "", "section 3 (2) [bullet];"), Line("section", "", "no number")]
    body = render(HEADER, lines).splitlines()[14:]
    assert body == ["3 (1) Text,", "    (4) and (5) [Repealed.]", "    section 3 (2) [bullet];",
                    "    no number"]


def test_letters_that_do_not_follow_the_open_clause_are_subclauses():
    lines = [Line("section", "74", "(1) No reprisal"), Line("clause", "a", "because,"),
             Line("clause", "i", "asks,"), Line("clause", "v", "gives,"), Line("clause", "v.1", "inquires,"),
             Line("clause", "a.1", "inserted clause;"), Line("clause", "b", "next clause;"),
             Line("subsection", "2", "Next"), Line("clause", "a", "fresh")]
    body = render(HEADER, lines).splitlines()[14:]
    assert body == ["74 (1) No reprisal", "(a) because,", "    (i) asks,", "    (v) gives,",
                    "    (v.1) inquires,", "(a.1) inserted clause;", "(b) next clause;",
                    "(2) Next", "(a) fresh"]


def test_i_after_h_is_a_subclause_when_followed_by_ii():
    lines = [Line("section", "5", "(1) Rules,"), Line("clause", "a", "a;"), Line("clause", "b", "b;"),
             Line("clause", "c", "c;"), Line("clause", "d", "d;"), Line("clause", "e", "e;"),
             Line("clause", "f", "f;"), Line("clause", "g", "g;"), Line("clause", "h", "h, being,"),
             Line("clause", "i", "first sub,"), Line("clause", "ii", "second sub;"),
             Line("subsection", "2", "Other,"), Line("clause", "a", "a;"), Line("clause", "b", "b;"),
             Line("clause", "c", "c;"), Line("clause", "d", "d;"), Line("clause", "e", "e;"),
             Line("clause", "f", "f;"), Line("clause", "g", "g;"), Line("clause", "h", "h;"),
             Line("clause", "i", "a real clause i;"), Line("clause", "j", "j.")]
    body = render(HEADER, lines).splitlines()[14:]
    assert body[9:11] == ["    (i) first sub,", "    (ii) second sub;"]
    assert body[-2:] == ["(i) a real clause i;", "(j) j."]


def _letters(upto: str) -> list[Line]:
    return [Line("clause", chr(c), f"{chr(c)};") for c in range(ord("a"), ord(upto) + 1)]


def _rendered(lines: list[Line]) -> list[str]:
    return render(HEADER, [Line("section", "9", "(1) Rules,")] + lines).splitlines()[15:]


def test_roman_continuation_v_after_iv_inside_u_is_a_subclause():
    romans = [Line("clause", r, f"{r} sub;") for r in ("i", "ii", "iii", "iv", "v")]
    out = _rendered(_letters("u") + romans)
    assert out[-5:] == ["    (i) i sub;", "    (ii) ii sub;", "    (iii) iii sub;",
                        "    (iv) iv sub;", "    (v) v sub;"]


def test_v_after_u_without_subclauses_is_a_clause():
    assert _rendered(_letters("v"))[-1] == "(v) v;"


def test_roman_continuation_x_after_ix_inside_w_is_a_subclause():
    romans = [Line("clause", r, f"{r} sub;")
              for r in ("i", "ii", "iii", "iv", "v", "vi", "vii", "viii", "ix", "x")]
    out = _rendered(_letters("w") + romans)
    assert out[-1] == "    (x) x sub;"
    assert out[-11] == "(w) w;"


def test_letter_gap_inside_a_provision_is_an_error():
    lines = [Line("section", "4", "(1) Rules,"), Line("clause", "a", "a;"), Line("clause", "b", "b;"),
             Line("clause", "d", "d, after a dropped clause.")]
    try:
        render(HEADER, lines)
    except ValueError as error:
        assert "(d)" in str(error)
        return
    raise AssertionError("expected ValueError for a letter gap")


def test_two_level_decimal_subsection_is_a_marker():
    lines = [Line("section", "7", "(1) Records."), Line("subsection", "7.1.1", "Retain.")]
    assert render(HEADER, lines).splitlines()[14:] == ["7 (1) Records.", "(7.1.1) Retain."]


def test_three_level_decimal_subsection_is_a_marker():
    lines = [Line("section", "141", "(1) Regulations."), Line("subsection", "2.0.3.1", "Organ donor.")]
    assert render(HEADER, lines).splitlines()[14:] == ["141 (1) Regulations.", "(2.0.3.1) Organ donor."]
