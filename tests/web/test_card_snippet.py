"""DESIGN 5.25: the card's snippet and summary are chosen in code. The snippet is three strings whose
concatenation is an exact substring of the quoted section text, at most 200 characters."""
import pytest

from jurisengine.web.card import CONTEXT, MAX_BOLD, MAX_SNIPPET, snippet, two_sentences

ON_22_1 = ("An employer shall pay an employee overtime pay of at least one and one-half times his or her "
           "regular rate for each hour of work in excess of 44 hours in each work week or, if another "
           "threshold is prescribed, that prescribed threshold. 2000, c. 41, s. 22 (1); 2011, c. 1, "
           "Sched. 7, s. 1 (2).")


def joined(s):
    return s["before"] + s["bold"] + s["after"]


def test_the_ontario_threshold_bolds_the_weekly_phrase():
    s = snippet(ON_22_1, numbers=["44"], question="How much overtime is this employee owed this week?")
    assert s["bold"] == "in excess of 44 hours in each work week"
    assert joined(s) in ON_22_1 and len(joined(s)) <= MAX_SNIPPET


def test_ellipsis_flags_say_where_the_substring_was_cut():
    s = snippet(ON_22_1, numbers=["44"], question="")
    assert s["cut_before"] is (not ON_22_1.startswith(joined(s)))
    assert s["cut_after"] is (not ON_22_1.endswith(joined(s)))
    assert "…" not in joined(s)


def test_a_number_inside_a_provision_label_or_a_longer_number_does_not_count():
    text = "(4) Subsection (1) applies after 440 hours. Pay is owed after 4 weeks of work."
    s = snippet(text, numbers=["4"], question="")
    assert s["bold"] == "is owed after 4 weeks of work"


def test_with_no_number_the_sentence_sharing_most_question_words_is_bold():
    text = ("This section applies to every employer. An employee is entitled to vacation pay of four "
            "percent of wages. Nothing here limits a contract.")
    s = snippet(text, numbers=[], question="How much vacation pay am I entitled to?")
    assert s["bold"] == "An employee is entitled to vacation pay of four percent of wages."


def test_with_no_shared_word_the_first_sentence_is_bold():
    text = "Every employer shall keep records. Records are kept for three years."
    s = snippet(text, numbers=[], question="Combien d'heures supplémentaires?")
    assert s["bold"] == "Every employer shall keep records."


def test_a_long_sentence_is_cut_to_the_bold_cap_on_a_word_boundary():
    text = " ".join(["employees"] * 40) + "."
    s = snippet(text, numbers=[], question="employees")
    assert len(s["bold"]) <= MAX_BOLD and text.startswith(s["bold"]) and s["cut_after"]
    assert not s["bold"].endswith(" ") and len(joined(s)) <= MAX_SNIPPET


@pytest.mark.parametrize("numbers", [["44"], []])
def test_context_is_whole_words_within_the_cap(numbers):
    s = snippet(ON_22_1, numbers=numbers, question="overtime work week")
    assert len(s["before"]) <= CONTEXT + 1 and len(s["after"]) <= CONTEXT + 1
    assert joined(s) in ON_22_1 and s["bold"]


def test_two_sentences_keeps_the_first_two_and_does_not_split_section_numbers_or_decimals():
    text = "Under s. 22(1) overtime starts after 44 hours. It is paid at 1.5 times the rate. A third one."
    assert two_sentences(text) == "Under s. 22(1) overtime starts after 44 hours. It is paid at 1.5 times the rate."
    assert two_sentences("One sentence only") == "One sentence only"


# Blind pass 2 on #170 (15 Nov).

def test_a_cross_reference_to_a_section_number_is_not_the_threshold():
    text = "An employer must pay overtime in accordance with section 40 if the employer requires work over 40 hours."
    s = snippet(text, numbers=["40"], question="")
    assert s["bold"] == "requires work over 40 hours"


def test_a_number_inside_a_longer_comma_number_does_not_count():
    s = snippet("Up to 1,440 hours, then 440 hours a year.", numbers=["440"], question="")
    assert s["bold"] == "then 440 hours a year"


def test_the_threshold_written_in_words_is_found():
    text = ("Except as otherwise provided by or under this Division\n"
            "the standard hours of work of an employee shall not exceed eight hours in a day and forty hours in a week;")
    s = snippet(text, numbers=["40"], question="")
    assert s["bold"] == "forty hours in a week"  # pass 3: the span starts after "and", never at the daily phrase


def test_two_sentences_does_not_split_a_chapter_citation():
    text = ("Under the Canada Labour Code, R.S.C. 1985, c. L-2, overtime starts after forty hours. "
            "It is paid at time and a half. A third.")
    assert two_sentences(text) == ("Under the Canada Labour Code, R.S.C. 1985, c. L-2, overtime starts after forty hours. "
                                   "It is paid at time and a half.")


# Blind pass 3 on #170 (15 Nov).

def test_a_number_or_a_short_word_before_a_full_stop_ends_a_sentence():
    text = "The weekly threshold in Ontario is 44. You worked 46 hours this week. You are owed overtime for 2."
    assert two_sentences(text) == "The weekly threshold in Ontario is 44. You worked 46 hours this week."
    assert two_sentences("Ask me. Then ask it. Third.") == "Ask me. Then ask it."


def test_the_weekly_span_starts_after_or_and_never_bolds_the_daily_limit():
    text = "An employer must pay overtime for any time over 8 hours a day or 40 hours a week."
    assert snippet(text, numbers=["40"], question="")["bold"] == "40 hours a week"


def test_a_word_rule_bold_never_starts_with_a_conjunction():
    text = "An employer shall pay the employee; or\nbe granted time off with pay for each overtime hour."
    s = snippet(text, numbers=[], question="time off for overtime")
    assert s["bold"] == "be granted time off with pay for each overtime hour."


def test_a_regulation_citation_initial_does_not_end_a_sentence():
    # delta check on #170: "O. Reg. 285/01" ended a sentence at "O." after the closed list replaced the length rule
    text = "Under O. Reg. 285/01 overtime differs. It is paid at the regular rate. Third one."
    assert two_sentences(text) == "Under O. Reg. 285/01 overtime differs. It is paid at the regular rate."
    assert two_sentences("See Ont. Reg. 1. Sch. 2 applies. It ends here. Third.") == "See Ont. Reg. 1. Sch. 2 applies."



# Follow-ups from #175 (15 Nov).

def test_the_word_rule_does_not_split_after_a_section_abbreviation():
    # (4)
    text = "Subject to s. 22 (1), the employer must pay overtime for each hour. Records are kept."
    s = snippet(text, numbers=[], question="Is overtime paid for each hour?")
    assert s["bold"].startswith("Subject to s. 22 (1), the employer must pay overtime")


def test_a_number_range_keeps_both_ends():
    # (5)
    s = snippet("Hours between 40 and 44 hours are paid at the regular rate.", numbers=["44"], question="")
    assert s["bold"] == "between 40 and 44 hours are paid at the regular rate"


def test_an_explanations_act_name_does_not_steer_the_snippet():
    # (6) the words after "of" name the Act; they are not words about the section's subject
    from jurisengine.web.card import snippet_question
    trace = [{"step": "explain", "section": "on-esa-2000:s22"}]
    assert snippet_question("What does section 22 of the Code say?", trace) == "What does section 22"
    assert snippet_question("What does section 22 of the Code say?", [{"step": "topic"}]) == \
        "What does section 22 of the Code say?"


def test_a_long_reference_sentence_bolds_from_its_start_and_a_short_one_whole():
    # found by probing real data for #175: "section 33 or 34", "section 45 or 46", a bare "9"
    # one sentence over 160 characters whose only digits are a reference list (a guard: the figure rule was withdrawn)
    text = ("Nothing in section 33 or 34 limits any agreement made under this Part between the employer and the "
            "employee about the timing of the vacation, the way vacation pay is paid, or the records kept of it.")
    bold = snippet(text, numbers=[], question="agreement")["bold"]
    assert not bold.startswith(("section", "33", "34")) and bold.startswith("Nothing in section")
    assert snippet("(1.13) 9", numbers=[], question="")["bold"] == "(1.13) 9"


def test_a_short_sentence_is_bolded_whole():
    text = "An employee is entitled to a vacation of at least 2 weeks. Records are kept."
    assert snippet(text, numbers=[], question="vacation")["bold"] == "An employee is entitled to a vacation of at least 2 weeks."



# Blind pass 1 on #179 (15 Nov): the figure rule (#175 item 1) is withdrawn; these pin what stays.

def test_with_no_computed_number_a_long_sentence_is_bolded_from_its_start():
    # item 1 stays open on #175: no figure rule, so the word rule's sentence is bolded from its start
    s = snippet(ON_22_1, numbers=[], question="How much overtime is this employee owed this week?")
    assert s["bold"].startswith("An employer shall pay an employee overtime pay")


def test_an_and_is_a_range_only_when_a_number_follows_it():
    text = "Hours over 8 and then 40 hours a week are paid at the overtime rate."  # "and" not followed by a number
    s = snippet(text, numbers=["40"], question="")
    assert not s["bold"].startswith("8")


def test_snippet_question_keeps_an_of_that_is_not_the_acts_name():
    from jurisengine.web.card import snippet_question
    trace = [{"step": "explain", "section": "on-esa-2000:s22"}]
    assert snippet_question("What does the hours of work section say?", trace) == \
        "What does the hours of work section say?"
    assert snippet_question("Explain s. 22(1) of the ESA", trace) == "Explain s. 22(1)"


def test_answer_card_uses_snippet_question_for_an_explanation():
    from types import SimpleNamespace
    from jurisengine.web.card import answer_card
    text = "The employer pays overtime for each hour. This Code applies to every employer."
    outcome = SimpleNamespace(jurisdiction="CA-ON", citations=[{"section_id": "x:s22", "citation": "X, s. 22"}],
                              trace=[{"step": "explain", "section": "x:s22"}])
    locale = {"summary.template_no_topic": "{jurisdiction_name} {as_of}"}
    card = answer_card(outcome, [("X, s. 22", text)], None, "What does section 22 of the Code say?", "2026-11-12", locale)
    assert card["citations"][0]["bold"] == "The employer pays overtime for each hour."



# Blind pass 2 on #179 (15 Nov).

def test_a_number_in_a_cross_reference_list_is_not_the_figure():
    # the number rule skips "34" in "section 33 or 34" and takes the figure (red when the list part of
    # _REFERENCE is removed)
    text = "Nothing in section 33 or 34 limits this. Overtime is paid after 34 hours a week."
    assert snippet(text, numbers=["34"], question="")["bold"] == "is paid after 34 hours a week"


def test_section_is_not_a_content_word_for_the_word_rule():
    # an explanation's question keeps "section"; it must not steer the bold to a cross-reference
    text = "The employer must pay overtime for each hour worked. A person appointed under section 133 hears appeals."
    assert snippet(text, numbers=[], question="What does section 22")["bold"] == \
        "The employer must pay overtime for each hour worked."


def test_a_list_label_does_not_end_a_statute_sentence():
    text = "The employer shall record the following information:\n1. The employee's name and address.\n2. The hours."
    bold = snippet(text, numbers=[], question="what information shall the employer record")["bold"]
    assert not bold.rstrip().endswith((": 1.", ":\n1.", " 1."))
    assert bold.startswith("The employer shall record the following information")



# Blind pass 3 on #179 (15 Nov): guards that fail under the mutations the pass ran.

def test_explain_is_not_a_content_word_for_the_word_rule():
    text = "The employer must pay overtime for each hour. Officers explain the rules to employees."
    assert snippet(text, numbers=[], question="Explain section 22")["bold"] == "The employer must pay overtime for each hour."


def test_a_number_ending_a_line_mid_text_still_ends_its_sentence():
    text = "The threshold is 44.\nOvertime is paid at the overtime rate."
    assert snippet(text, numbers=[], question="overtime rate")["bold"] == "Overtime is paid at the overtime rate."


def test_a_list_label_after_a_colon_on_the_same_line_does_not_end_a_sentence():
    text = "The employer shall record this information: 1. The employee's name. Records are kept for three years."
    assert snippet(text, numbers=[], question="employee name")["bold"] == \
        "The employer shall record this information: 1. The employee's name."
