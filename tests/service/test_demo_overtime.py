"""Beat 1's computed line (DESIGN 5.9): the weekly threshold comes from the cited text, and the
hours owed are printed outside the validated answer (review #38 B6)."""
from jurisengine.demo.overtime import computed_line, weekly_threshold

ON = ("22 (1) Subject to subsection (1.1), an employer shall pay an employee overtime pay of at least one "
      "and one-half times his or her regular rate for each hour of work in excess of 44 hours in each work week")
BC = ("35 (1) An employer must pay an employee overtime wages in accordance with section 40 if the employer "
      "requires, or directly or indirectly allows, the employee to work more than 8 hours a day or 40 hours a week.")


def test_the_weekly_threshold_is_read_from_the_text():
    assert weekly_threshold(ON) == 44
    assert weekly_threshold(BC) == 40  # not the 8 hours a day


def test_text_with_no_weekly_threshold_gives_none():
    assert weekly_threshold("overtime wages for time over 8 hours a day") is None


def test_the_computed_line_names_its_source_and_says_it_is_not_validated():
    line = computed_line(46, [("ESA, s. 22(1)", ON)])
    assert line == ("  computed (not part of the validated answer): 46 - 44 = 2 hours owed at the overtime "
                    "rate, if every hour worked counts toward the weekly total (the statute may limit which "
                    "hours count); threshold read from ESA, s. 22(1)")


def test_a_text_allowing_a_prescribed_threshold_says_none_is_assumed():
    line = computed_line(46, [("s. 22(1)", ON + " or, if another threshold is prescribed, that prescribed threshold")])
    assert "and no other threshold is prescribed for this worker" in line
    assert "prescribed" not in computed_line(46, [("s. 35(1)", BC)])


def test_the_first_cited_section_stating_a_threshold_is_used():
    line = computed_line(46, [("s. 40(3)", "time over 8 hours a day"), ("s. 35(1)", BC)])
    assert "46 - 40 = 6 hours owed at the overtime rate" in line
    assert line.endswith("threshold read from s. 35(1)")


def test_no_threshold_says_so_and_never_guesses():
    assert computed_line(46, [("s. 1", "no number")]) == (
        "  computed: NONE (no weekly threshold stated in the cited text)")


def test_hours_at_or_under_the_threshold_owe_nothing():
    assert "40 hours, threshold 44: 0 hours owed" in computed_line(40, [("s. 22(1)", ON)])
