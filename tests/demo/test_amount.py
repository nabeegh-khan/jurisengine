"""DESIGN 5.10: the demo page's amount is arithmetic on the cited text and the record's hours.
Texts below are copied verbatim from data/corpus (ON ESA s. 22(1), BC ESA ss. 35(1), 40(1)-(3),
CLC ss. 169(1), 174(1), AB ESC ss. 21, 22(1)); no threshold or rate is written into the code under test."""
import pytest

from jurisengine.demo.amount import (compute_amount, daily_count_cap, daily_threshold,
                                     rate_multiple, weekly_threshold)

ON_22_1 = ("Subject to subsection (1.1), an employer shall pay an employee overtime pay of at least "
           "one and one-half times his or her regular rate for each hour of work in excess of 44 hours "
           "in each work week or, if another threshold is prescribed, that prescribed threshold.")
BC_35_1 = ("An employer must pay an employee overtime wages in accordance with section 40 if the employer "
           "requires, or directly or indirectly allows, the employee to work more than 8 hours a day or "
           "40 hours a week.")
BC_40_1 = ("An employer must pay an employee who works over 8 hours a day, and is not working under an "
           "averaging agreement under section 37,\n(a) 1 1/2 times the employee's regular wage for the "
           "time over 8 hours, and\n(b) double the employee's regular wage for any time over 12 hours.")
BC_40_2 = ("An employer must pay an employee who works over 40 hours a week, and is not working under an "
           "averaging agreement under section 37, 1 1/2 times the employee's regular wage for the time "
           "over 40 hours.")
BC_40_3 = ("For the purpose of calculating weekly overtime under subsection (2), only the first 8 hours "
           "worked by an employee in each day are counted, no matter how long the employee works on any "
           "day of the week.")
CLC_169_1 = ("Except as otherwise provided by or under this Division\n(a) the standard hours of work of an "
             "employee shall not exceed eight hours in a day and forty hours in a week; and\n(b) no employer "
             "shall cause or permit an employee to work longer hours than eight hours in any day or forty "
             "hours in any week.")
CLC_174_1 = ("Subject to any regulations made under section 175, when an employee is required or permitted "
             "to work overtime, they are entitled to\n(a) be paid for the overtime at a rate of wages not "
             "less than one and one-half times their regular rate of wages; or\n(b) be granted not less "
             "than one and one-half hours of time off with pay for each hour of overtime worked, subject "
             "to subsections (2) to (5).")

# AB ESC s. 21 as provision_text returns it: the lead-in, then (a) and (b), whose rows hold no label
AB_21 = ("Overtime hours in respect of a work week are\nthe total of an employee\u2019s hours of work in "
         "excess of 8 on each work day in the work week, or\nan employee\u2019s hours of work in excess of "
         "44 hours in the work week, whichever is greater, and, if the hours in clauses (a) and (b) are "
         "the same, the overtime hours are those common hours.")
AB_22_1 = ("An employer must pay an employee overtime pay for overtime hours at an overtime rate that is at "
           "least 1.5 times the employee\u2019s wage rate.")

WEEK_46 = [8, 8, 8, 8, 8, 6, 0]  # five 8-hour days and a 6-hour Saturday (DESIGN 5.9)


@pytest.mark.parametrize("text, expected", [
    (ON_22_1, 44), (BC_35_1, 40), (BC_40_2, 40), (CLC_169_1, 40),
    (BC_40_1, None),  # "8 hours a day" is never a weekly threshold
    (BC_40_3, None), (CLC_174_1, None), ("", None),
])
def test_weekly_threshold_digits_and_words(text, expected):
    assert weekly_threshold(text) == expected


@pytest.mark.parametrize("text, expected", [
    (ON_22_1, 1.5), (BC_40_2, 1.5), (CLC_174_1, 1.5), (BC_35_1, None), (CLC_169_1, None),
])
def test_rate_multiple_read_from_text(text, expected):
    assert rate_multiple(text) == expected


def test_rate_written_as_a_decimal_is_read():
    assert rate_multiple(AB_22_1) == 1.5
    assert rate_multiple("at least 1.5 hours of time off") is None


def test_time_off_hours_are_not_a_rate():
    assert rate_multiple("be granted not less than one and one-half hours of time off with pay") is None


def test_daily_cap_and_daily_threshold():
    assert daily_count_cap(BC_40_3) == 8
    assert daily_count_cap(ON_22_1) is None
    assert daily_threshold(BC_40_1) == 8
    assert daily_threshold(ON_22_1) is None


def test_ontario_46_hours_is_2_at_one_and_a_half():
    a = compute_amount(WEEK_46, [("ESA 2000, s. 22(1)", ON_22_1)])
    assert (a.counted, a.threshold, a.owed, a.rate) == (46, 44, 2, 1.5)
    assert a.threshold_citation == a.rate_citation == "ESA 2000, s. 22(1)"
    assert a.prescribed and not a.daily_note and not a.capped


def test_bc_46_hours_is_6_with_first_8_rule():
    cited = [("ESA, s. 35(1)", BC_35_1), ("ESA, s. 40(2)", BC_40_2), ("ESA, s. 40(3)", BC_40_3)]
    a = compute_amount(WEEK_46, cited)
    assert (a.counted, a.threshold, a.owed, a.rate) == (46, 40, 6, 1.5)
    assert a.capped and not a.prescribed


def test_bc_long_day_counts_8_toward_the_week_and_its_2_daily_hours_are_owed():
    # DESIGN 5.10 as amended 14 Nov 2026: daily plus weekly where s. 40(3) caps the count at the daily threshold
    cited = [("ESA, s. 40(1)", BC_40_1), ("ESA, s. 40(2)", BC_40_2), ("ESA, s. 40(3)", BC_40_3)]
    a = compute_amount([10, 8, 8, 8, 8, 0, 0], cited)
    assert (a.worked, a.counted, a.daily_excess, a.weekly_excess, a.owed) == (42, 40, 2, 0, 2)
    assert a.rule == "daily_plus_weekly" and a.rule_citation == "ESA, s. 40(3)"
    assert not a.daily_note


TRAP = [10, 10, 10, 10, 6, 0, 0]  # 46 hours: four 10-hour days and a 6-hour day
BC_PAGE = [("BC ESA, s. 35(1)", BC_35_1), ("BC ESA, s. 40(2)", BC_40_2), ("BC ESA, s. 40(3)", BC_40_3)]
# the page's Alberta citations since item 4 (task JE_14nov_1700_A): s. 21(a), s. 21(b), s. 22(1), as provision_text gives them
AB_21_A = "the total of an employee\u2019s hours of work in excess of 8 on each work day in the work week, or"
AB_21_B = ("an employee\u2019s hours of work in excess of 44 hours in the work week, whichever is greater, and, if the "
           "hours in clauses (a) and (b) are the same, the overtime hours are those common hours.")
AB_PAGE = [("AB ESC, s. 21(a)", AB_21_A), ("AB ESC, s. 21(b)", AB_21_B), ("AB ESC, s. 22(1)", AB_22_1)]


def test_daily_overtime_trap_bc_four_10_hour_days_and_6_is_8_not_6():
    a = compute_amount(TRAP, BC_PAGE)
    assert (a.worked, a.counted, a.daily_threshold) == (46, 38, 8)
    assert (a.daily_excess, a.weekly_excess, a.owed) == (8, 0, 8)
    assert a.rule == "daily_plus_weekly" and a.rate == 1.5


def test_bc_adds_daily_and_weekly_when_both_are_owed():
    # verifier pass 1 on #149: no earlier case had both parts above zero, so max() survived
    a = compute_amount([10, 10, 10, 10, 8, 8, 0], BC_PAGE)
    assert (a.counted, a.daily_excess, a.weekly_excess, a.owed) == (48, 8, 8, 16)


def test_fractional_hours_are_rounded_to_two_decimals():
    # verifier pass 2 on #149: six 8.1-hour days gave 8.599999999999998
    a = compute_amount([8.1] * 6 + [0], BC_PAGE)
    assert (a.worked, a.counted, a.daily_excess, a.weekly_excess, a.owed) == (48.6, 48, 0.6, 8, 8.6)


def test_bc_46_hour_record_still_owes_6_with_no_daily_excess():
    a = compute_amount(WEEK_46, BC_PAGE)
    assert (a.daily_excess, a.weekly_excess, a.owed, a.rule) == (0, 6, 6, "daily_plus_weekly")


def test_alberta_reads_the_work_week_threshold_and_the_daily_limb():
    assert weekly_threshold(AB_21) == 44
    assert daily_threshold(AB_21) == 8
    assert rate_multiple(AB_22_1) == 1.5


def test_alberta_46_hour_record_owes_2_the_greater_of_daily_0_and_weekly_2():
    a = compute_amount(WEEK_46, AB_PAGE)
    assert (a.threshold, a.daily_excess, a.weekly_excess, a.owed, a.rate) == (44, 0, 2, 2, 1.5)
    assert a.rule == "greater" and a.rule_citation == "AB ESC, s. 21(b)"
    assert a.threshold_citation == "AB ESC, s. 21(b)" and a.rate_citation == "AB ESC, s. 22(1)"
    assert a.daily_threshold == 8  # read from s. 21(a)


def test_alberta_trap_days_owe_8_the_greater_of_daily_8_and_weekly_2():
    a = compute_amount(TRAP, AB_PAGE)
    assert (a.daily_excess, a.weekly_excess, a.owed, a.rule) == (8, 2, 8, "greater")


def test_ontario_trap_days_owe_2_weekly_only():
    a = compute_amount(TRAP, [("ESA 2000, s. 22(1)", ON_22_1)])
    assert (a.daily_excess, a.weekly_excess, a.owed, a.rule) == (None, 2, 2, "weekly")
    assert a.rule_citation is None and not a.daily_note


def test_federal_daily_threshold_without_a_combination_cue_stays_weekly_with_the_note():
    a = compute_amount(TRAP, [("CLC, s. 169(1)", CLC_169_1), ("CLC, s. 174(1)", CLC_174_1)])
    assert (a.daily_excess, a.weekly_excess, a.owed, a.rule) == (None, 6, 6, "weekly")
    assert a.daily_note


def test_a_cap_that_differs_from_the_daily_threshold_does_not_add_daily_hours():
    cap_10 = BC_40_3.replace("first 8 hours", "first 10 hours")
    a = compute_amount(TRAP, [("s. 35(1)", BC_35_1), ("s. 40(2)", BC_40_2), ("cap", cap_10)])
    assert (a.counted, a.owed, a.rule, a.daily_excess) == (46, 6, "weekly", None)
    assert a.daily_note


def test_federal_46_hours_is_6_from_number_words():
    a = compute_amount(WEEK_46, [("CLC, s. 169(1)", CLC_169_1), ("CLC, s. 174(1)", CLC_174_1)])
    assert (a.threshold, a.owed, a.rate) == (40, 6, 1.5)
    assert a.threshold_citation == "CLC, s. 169(1)" and a.rate_citation == "CLC, s. 174(1)"


def test_under_threshold_owes_zero_never_negative():
    assert compute_amount([8, 8, 8, 0, 0, 0, 0], [("s", ON_22_1)]).owed == 0


def test_no_threshold_in_cited_text_gives_no_amount():
    assert compute_amount(WEEK_46, [("CLC, s. 174(1)", CLC_174_1)]) is None


def test_rate_absent_is_none_not_guessed():
    a = compute_amount(WEEK_46, [("ESA, s. 35(1)", BC_35_1)])
    assert a.owed == 6 and a.rate is None and a.rate_citation is None


@pytest.mark.parametrize("text, expected", [
    (BC_35_1, 8),     # "more than 8 hours a day"
    (CLC_169_1, 8),   # "eight hours in a day"
    (BC_40_1, 8),     # "over 8 hours a day"
    (BC_40_2, None), (ON_22_1, None),
])
def test_daily_threshold_in_each_wording_the_cited_sections_use(text, expected):
    assert daily_threshold(text) == expected


def test_no_demo_record_has_a_day_over_12_hours():
    # DESIGN 5.10 limit: BC s. 40(1)(b) double time over 12 hours a day is not cited, so the card
    # would show such hours at the single rate; a record that adds such a day must change the design
    import json
    from pathlib import Path
    records = json.loads((Path(__file__).resolve().parents[2] / "data" / "demo" / "employees.json")
                         .read_text(encoding="utf-8-sig"))
    assert records and all(max(r["hours"]) <= 12 for r in records)
