from corpus.ontario_doc import classify, paragraphs

NB = "\xa0\xa0"


def test_fields_reduced_to_visible_text_and_split_on_paragraphs():
    raw = ('22 (1)' + NB + 'See \x13 HYPERLINK "http://x" \\l "s1" \x01\x14section 5\x15 here.\r'
           '(2)' + NB + 'Next.').encode("cp1252")
    assert paragraphs(raw) == ["22 (1)" + NB + "See section 5 here.", "(2)" + NB + "Next."]


def test_classifies_body_and_drops_toc_amendments_and_tail():
    paras = [
        "CONTENTS",
        "PART I\x0bDEFINITIONS\x07\x07Section 1.\x07Definitions\x07\x07",
        "PART Viii\x0bOVERTIME PAY",
        "Overtime threshold",
        "22 (1)" + NB + "Pay overtime after 44 hours.  2000, c. 41, s. 22 (1).",
        "Same, two or more regular rates",
        "(1.1)" + NB + "If two rates,",
        "\t(a)\tfirst clause;",
        "\t(i)\tsubclause stays a marker line",
        "\t1.\tA numbered paragraph.",
        "\t(A)\tAn uppercase clause.",
        "(3)-(5)" + NB + "Repealed:  2001, c. 9.",
        "Section Amendments with date in force (d/m/y)",
        "2001, c.\xa09, Sched.\xa0I, s.\xa01 (4) - 4/09/2001",
        "\t21.3-21.7",
        "Minimum wage",
        "23 (1)" + NB + "Pay minimum wage.",
        "143 Repealed: 2019, c. 12, s. 42 (2).",
        "______________",
        "Français",
    ]
    got = [(line.kind, line.number, line.text) for line in classify(paras)]
    assert got == [
        ("heading", "", "PART VIII OVERTIME PAY"),
        ("heading", "", "Overtime threshold"),
        ("section", "22", "(1) Pay overtime after 44 hours. 2000, c. 41, s. 22 (1)."),
        ("heading", "", "Same, two or more regular rates"),
        ("subsection", "1.1", "If two rates,"),
        ("clause", "a", "first clause;"),
        ("clause", "i", "subclause stays a marker line"),
        ("text", "", "1. A numbered paragraph."),
        ("text", "", "(A) An uppercase clause."),
        ("heading", "", "Minimum wage"),
        ("section", "23", "(1) Pay minimum wage."),
        ("section", "143", "Repealed: 2019, c. 12, s. 42 (2)."),
    ]


def test_markerless_line_not_before_an_opener_is_continuation():
    paras = [
        "PART I\x0bDEFINITIONS",
        "Definitions",
        "1 (1)" + NB + "In this Act,",
        "“agent” includes a person; (“mandataire”)",
        "“benefit plan” means a plan.",
    ]
    got = [(line.kind, line.text) for line in classify(paras)]
    assert got[-2:] == [("text", "“agent” includes a person; (“mandataire”)"),
                        ("text", "“benefit plan” means a plan.")]


def test_formula_line_is_not_a_section():
    paras = ["PART I\x0bX", "34 (1)" + NB + "Ratio is,", "2 × A × the ratio", "\twhere,"]
    got = [(line.kind, line.number) for line in classify(paras)]
    assert got == [("heading", ""), ("section", "34"), ("text", ""), ("text", "")]


NOTE = "Note: On a day to be named by proclamation of the Lieutenant Governor, "


def test_not_in_force_substitution_is_dropped():
    paras = [
        "PART XIV\x0bLEAVES",
        "End of parental leave",
        "49 (1)" + NB + "Old in-force text.",
        NOTE + "subsection 49 (1) of the Act is repealed and the following substituted: (See: 2024)",
        "End of parental leave",
        "(1)" + NB + "New text not in force,",
        "\t(a)\tnew clause.",
        "Transition",
        "(1.1)" + NB + "In-force subsection.",
        NOTE + "paragraph 4 of subsection 3 (5) of the Act is repealed. (See: 2018)",
        "(2)" + NB + "Still in force.",
    ]
    got = [(line.kind, line.number, line.text) for line in classify(paras)]
    assert got == [
        ("heading", "", "PART XIV LEAVES"),
        ("heading", "", "End of parental leave"),
        ("section", "49", "(1) Old in-force text."),
        ("heading", "", "Transition"),
        ("subsection", "1.1", "In-force subsection."),
        ("subsection", "2", "Still in force."),
    ]


def test_not_in_force_added_section_is_dropped():
    paras = [
        "PART XIV\x0bLEAVES",
        "48 (1)" + NB + "In force.",
        NOTE + "the Act is amended by adding the following section: (See: 2024)",
        "Placement of a child leave",
        "48.1 (1)" + NB + "Added, not in force.",
        "(2)" + NB + "Also not in force.",
        "Parental leave ends",
        "49 (1)" + NB + "In force again.",
    ]
    got = [(line.kind, line.number) for line in classify(paras)]
    assert got == [("heading", ""), ("section", "48"), ("heading", ""), ("section", "49")]


def test_single_space_section_opener_and_monotonic_numbers():
    paras = ["PART I\x0bX", "Settlements", "6 A settlement made on behalf.", "41.2 In this Part,",
             "34 Months are counted here but 34 is behind 41.2.", "132 A person who contravenes."]
    got = [(line.kind, line.number) for line in classify(paras)]
    assert got == [("heading", ""), ("heading", ""), ("section", "6"), ("section", "41.2"),
                   ("text", ""), ("section", "132")]


def test_subsections_with_two_decimal_levels_open_provisions():
    paras = ["PART XXVIII\x0bREGULATIONS", "141 (1)" + NB + "Regulations,", "(2)" + NB + "Plans,",
             "\t(a)\tfirst;", "Regulations re organ donor leave", "(2.0.1)" + NB + "May make regulations,",
             "\t(a)\tprescribing organs."]
    got = [(line.kind, line.number) for line in classify(paras)]
    assert got == [("heading", ""), ("section", "141"), ("subsection", "2"), ("clause", "a"),
                   ("heading", ""), ("subsection", "2.0.1"), ("clause", "a")]


def test_note_and_repealed_section_right_after_amendments_block_are_seen():
    paras = [
        "PART XIV\x0bLEAVES",
        "47 (1)" + NB + "In force leave.",
        "Section Amendments with date in force (d/m/y)",
        "2017, c.\xa022, Sched.\xa01, s.\xa030 - 01/01/2018",
        NOTE + "the Act is amended by adding the following section: (See: 2024, c. 41, Sched. 1, s. 3)",
        "Placement of a child leave",
        "47.1 (1)" + NB + "Added, not in force.",
        "Parental leave",
        "48 (1)" + NB + "In force again.",
        "Section Amendments with date in force (d/m/y)",
        "2019, c. 4 - 03/04/2019",
        "48.1 Repealed: 2019, c. 12, s. 42 (2).",
        "Part XXIX: REPEALED: 2019, c. 12, s. 42 (2).",
    ]
    got = [(line.kind, line.number) for line in classify(paras)]
    assert got == [("heading", ""), ("section", "47"), ("heading", ""), ("section", "48"),
                   ("section", "48.1"), ("heading", "")]


def test_stacked_headings_before_an_opener_are_all_headings():
    paras = [
        "PART XI\x0bVACATION",
        "33 (4)" + NB + "Last provision text.",
        "Alternative Vacation Entitlement Year",
        "Alternative vacation entitlement year",
        "34 (1)" + NB + "Next provision.",
        "“day” means a day;",
        "Same",
        "(2)" + NB + "Second.",
    ]
    got = [(line.kind, line.text) for line in classify(paras)]
    assert got[2:4] == [("heading", "Alternative Vacation Entitlement Year"),
                        ("heading", "Alternative vacation entitlement year")]
    assert got[5:7] == [("text", "“day” means a day;"), ("heading", "Same")]


def test_marginal_notes_ending_in_punctuation_are_headings_but_definitions_are_not():
    paras = [
        "PART XV\x0bTERMINATION AND SEVERANCE OF EMPLOYMENT",
        "Interpretation",
        "Meaning of “establishment”",
        "53.1 (1)" + NB + "In this Part,",
        "“employer” means a person.",
        "Deductions, etc.",
        "54 No employer shall terminate.",
    ]
    got = [(line.kind, line.text) for line in classify(paras)]
    assert got[1:3] == [("heading", "Interpretation"), ("heading", "Meaning of “establishment”")]
    assert got[4] == ("text", "“employer” means a person.")
    assert got[5] == ("heading", "Deductions, etc.")


def test_part_heading_title_is_upper_case():
    got = classify(["PART XV\x0bTERMINATION and severance OF EMPLOYMENT", "54 No employer."])
    assert got[0].text == "PART XV TERMINATION AND SEVERANCE OF EMPLOYMENT"


def test_citation_lines_stay_text_and_comma_listed_repealed_ranges_are_dropped():
    paras = [
        "PART VII\x0bRECORDS",
        "15 (1)" + NB + "Every employer shall record,",
        "2000, c. 41, s. 15 (1); 2017, c. 22, Sched. 1, s. 8 (1, 3).",
        "Same",
        "(2)" + NB + "Second.",
        "(3), (4) Repealed: 2019, c. 4, Sched. 9, s. 2 (2).",
        "Retention",
        "(5)" + NB + "Fifth.",
    ]
    got = [(line.kind, line.text) for line in classify(paras)]
    assert got == [
        ("heading", "PART VII RECORDS"),
        ("section", "(1) Every employer shall record,"),
        ("text", "2000, c. 41, s. 15 (1); 2017, c. 22, Sched. 1, s. 8 (1, 3)."),
        ("heading", "Same"),
        ("subsection", "Second."),
        ("heading", "Retention"),
        ("subsection", "Fifth."),
    ]
