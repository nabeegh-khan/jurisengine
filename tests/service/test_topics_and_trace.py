"""Topic classification rules and the inspection trace printout."""
import pytest

from jurisengine.service.pipeline import Outcome
from jurisengine.service.topics import classify, load_topic_rules
from jurisengine.service.trace_print import format_outcome

RULES = load_topic_rules("en")


@pytest.mark.parametrize("question, topic", [
    ("I worked 46 hours this week. How much overtime am I owed?", "overtime_weekly"),
    ("Do I get overtime after 8 hours in a day?", "overtime_daily"),
    ("Is daily overtime a thing here?", "overtime_daily"),
    ("Am I paid for Canada Day, a statutory holiday?", "public_holidays"),
    ("How many weeks of vacation do I get?", "vacation"),
    ("How much notice must my employer give before terminating me?", "termination_notice"),
    ("Am I owed severance pay if I'm terminated after six years?", "severance_pay"),
    ("What is the minimum wage?", None),
])
def test_classify(question, topic):
    assert classify(question, RULES) == topic


def test_trace_printout_shows_every_step_and_the_outcome():
    outcome = Outcome("refusal", None, "Cannot tell.", [], [
        {"instrument_id": "on-esa-2000", "citation": "ESA 2000, s. 3(1)", "url": "https://on"}],
        "JURISDICTION_UNRESOLVED",
        [{"step": "resolve", "jurisdiction": None, "considered": ["work_location", "sufficient_connection"]},
         {"step": "refuse", "reason_code": "JURISDICTION_UNRESOLVED"}])
    lines = format_outcome(outcome).splitlines()
    assert lines[0] == "status: refusal  jurisdiction: -  reason: JURISDICTION_UNRESOLVED"
    assert "  resolve: jurisdiction=None considered=['work_location', 'sufficient_connection']" in lines
    assert "  scope: ESA 2000, s. 3(1) <https://on>" in lines
    assert lines[-1] == "Cannot tell."


def test_classification_folds_accents():
    rules = [{"topic": "x", "all_of": [], "any_of": ["cafe"]}]
    assert classify("Le CAFÉ est fermé", rules) == "x"


def test_terms_fold_accents_instead_of_splitting_words():
    from jurisengine.service.retrieval import terms

    assert terms("heures supplémentaires") == {"heure", "supplementaire"}


@pytest.mark.parametrize("question", [
    "Does my employer have to give notice before monitoring my email?",
    # "a complaint about harassment" left this list on 13 Nov 2026: harassment is a topic (DESIGN 5.18)
    "Can I take a holiday from paying union dues?",
    "I noticed my employer has deducted union dues wrongly for two years, what can I do?",
    "I noticed my manager is quite rude to me, can I complain?",
    "Is my employer liable for an injury at the holiday office party?",
    "My employer gave me two weeks notice of a schedule change",
    "Is the Terminator a good movie to watch at work?",
    "I was fired last week. Does my employer still owe me overtime for my 50-hour weeks?",
    "I was let go; how many hours a week before overtime applies?",
    "Do I get vacation pay on my severance?",
    "I'm being fired, do I get vacation pay?",
])
def test_off_topic_questions_that_share_a_word_with_a_rule_get_no_topic(question):
    """Review B2 verifier pass 1: these were answered with a cell's rule quoted first."""
    assert classify(question, RULES) is None


def test_rule_terms_match_whole_words_only():
    rules = [{"topic": "x", "all_of": [], "any_of": ["notice"]}]
    assert classify("It went unnoticed", rules) is None
    assert classify("Notice periods", rules) == "x"
    assert classify("noticed late", rules) is None  # whole words: "noticed" is not "notice"
    assert classify("Two notices", rules) == "x"  # a plural s is allowed


@pytest.mark.parametrize("question, topic", [
    ("How many weeks\u2019 notice do I get?", "termination_notice"),  # guards the apostrophe fold
    ("Is overtime pay owed daily, after 8 hours in a day?", "overtime_daily"),
    ("Do I get paid for public holidays?", "public_holidays"),
    ("I was terminated without cause after four years", "termination_notice"),
    ("What termination pay am I owed?", "termination_notice"),
    ("How many weeks of notice are owed after five years?", "termination_notice"),
])
def test_wording_that_must_keep_its_topic(question, topic):
    assert classify(question, RULES) == topic


def test_a_refining_topic_replaces_its_parent_but_two_unrelated_topics_mean_no_topic():
    rules = [{"topic": "daily", "all_of": ["overtime"], "any_of": ["a day"], "refines": "weekly"},
             {"topic": "weekly", "all_of": [], "any_of": ["overtime"]},
             {"topic": "notice", "all_of": [], "any_of": ["fired"]}]
    assert classify("overtime a day", rules) == "daily"
    assert classify("overtime", rules) == "weekly"
    assert classify("fired, and overtime?", rules) is None


@pytest.mark.parametrize("question, topic", [
    ("Can my employer make me work overtime without a day's notice?", "overtime_weekly"),
    ("Is there overtime for a day off?", "overtime_weekly"),
    ("I worked 10 hours a day for 5 days, 50 hours this week. How much overtime am I owed?", "overtime_daily"),
    ("Is overtime pay owed daily, after 8 hours in a day?", "overtime_daily"),
    ("Do I get overtime for an 8-hour a day shift?", "overtime_daily"),  # pins the 'hour a day' phrase
])
def test_daily_overtime_needs_a_daily_hours_phrase(question, topic):
    """#46: 'a day' alone ('a day off', 'a day's notice') no longer means daily overtime. The two
    daily cases are guards: they classified as daily before the change too."""
    assert classify(question, RULES) == topic


def test_a_harassment_question_is_now_the_workplace_harassment_topic():  # DESIGN 5.18
    from jurisengine.service.topics import load_topic_rules
    assert classify("Is my employer allowed to dismiss a complaint about harassment?",
                    load_topic_rules("en")) == "workplace_harassment"


# Verifier pass 1 on #164 (14 Nov 2026): phrases for an employer ending the job also match these
# non-termination questions; added to the termination rule, they turned safe refusals into wrong
# answers (first list) and correct answers into ambiguous refusals (second list). Guards for any
# future change to the termination rule (DESIGN 5.5, refusal precision on termination notice).
NOT_TERMINATION = [
    'What happens at the end of my job interview?',
    'I want to end my job search; does my employer have to give a reference?',
    'At the end of my job each day I lock up; am I paid for that time?',
    'Can I end my job early to pick up my kids?',
    'If I end my job, how much notice do I have to give my employer?',
    'I want to end my job; do I have to give two weeks notice?',
    'When I ended my job shadowing program, was I owed wages?',
    'Does my unpaid break count toward the end of my job hours?',
    'Is there extra pay if the end of my job shift runs past midnight?',
    'Who pays for training I take at the end of my job orientation?',
    'Can my employer require me to end my job duties at 5pm without breaks?',
    "I'm thinking of ending my job and starting a business. Any minimum wage rules?",
    'Will my employer let me go home early without pay?',
    'Can I end my shift early if I worked through lunch?',
    'Do I have to give my employer notice if I quit?',
]
OTHER_TOPIC_KEPT = [
    'Do I get vacation pay at the end of my job contract?',
    'How much vacation do I get before I end my job?',
    'I plan on ending my job next month to travel. How much vacation pay is owed?',
    'Is overtime paid at the end of my job week?',
    'Do I get paid for public holidays near the end of my job?',
    'Can I take annual leave at the end of my job placement?',
    'What vacation pay is owed when my employer ends my job?',
    'Am I owed unused vacation pay at the end of my job?',
]


@pytest.mark.parametrize("question", NOT_TERMINATION)
def test_job_ending_lookalikes_are_not_termination_questions(question):
    assert classify(question, load_topic_rules("en")) != "termination_notice"


@pytest.mark.parametrize("question", OTHER_TOPIC_KEPT)
def test_a_question_about_another_topic_at_the_end_of_a_job_keeps_its_topic(question):
    assert classify(question, load_topic_rules("en")) not in (None, "termination_notice")
