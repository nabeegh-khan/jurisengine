"""DESIGN 5.14 (#91): a question that states averaging is answered from the averaging provision,
not from a weekly rule that excludes a worker under an averaging agreement (BC ESA s. 40(2))."""
import re
from datetime import date
from pathlib import Path

import pytest

from jurisengine.service.locale import load_locale
from jurisengine.service.memory_ports import MemoryPorts
from jurisengine.service.pipeline import Request, answer
from jurisengine.service.topics import classify, load_topic_rules, topic_set

ROOT = Path(__file__).resolve().parents[2]
AS_OF = date(2026, 11, 12)
PROBE = "We have an averaging agreement. After how many hours is overtime owed?"
WORKERS = {"CA-ON": ("p-ana", "e-on"), "CA-BC": ("p-ben", "e-bc"),
           "CA": ("p-chen", "e-bank"), "CA-AB": ("p-abw", "e-abw")}
PER_JURISDICTION = [  # (jurisdiction, question, the cell's sections in section ID order, as pinned)
    ("CA-ON", "My employer and I have an averaging agreement. When is overtime owed?",
     ["on-esa-2000:s22(1)", "on-esa-2000:s22(2)"]),
    ("CA-BC", "My hours are averaged over two weeks. When do I get overtime?",
     ["bc-esa-1996:s37(1)", "bc-esa-1996:s37(5)", "bc-esa-1996:s37(6)"]),
    ("CA", "Can my employer average my hours over several weeks for overtime?",
     ["ca-clc-1985:s169(1)", "ca-clc-1985:s169(2)", "ca-clc-1985:s174(1)"]),
    ("CA-AB", "I work under an averaging arrangement. When is overtime pay owed?", ["ab-esc-2000:s23.1(1)"]),
]
STATUTE = {"CA": "ca-clc-1985", "CA-AB": "ab-esc-2000"}


@pytest.fixture(scope="module")
def ports():
    return MemoryPorts.from_files(sorted((ROOT / "data" / "corpus").glob("*.txt")), ROOT / "data" / "seed", "en")


def ask(ports, question, jurisdiction):
    person, employer = WORKERS[jurisdiction]
    return answer(Request(question, person, employer, None, AS_OF), ports, load_locale("en"))


def topic_of(outcome):
    return next(s for s in outcome.trace if s["step"] == "topic")["topic"]


def cited(outcome):
    return [c["section_id"] for c in outcome.citations]


OTHER_TOPICS = [  # (question, the topic main gives it); delta check of dd2232a
    ("Are my hours of work averaged when calculating my holiday pay?", "public_holidays"),
    ("Is my vacation pay calculated on hours of work averaged over the year?", "vacation"),
    ("Can my hours of work be averaged to reduce my termination pay?", "termination_notice"),
    ("My hours of work may be averaged. How much vacation do I get?", "vacation"),
    ("Are my hours averaged when calculating my holiday pay?", "public_holidays"),
]


@pytest.mark.parametrize("jurisdiction", ["CA-ON", "CA-BC"])
@pytest.mark.parametrize("question, topic", OTHER_TOPICS)
def test_averaged_hours_in_another_topic_keep_that_topic(ports, jurisdiction, question, topic):
    assert topic_of(ask(ports, question, jurisdiction)) == topic


@pytest.mark.parametrize("jurisdiction", sorted(WORKERS))
def test_averaged_hours_without_overtime_are_not_the_averaging_topic(ports, jurisdiction):
    out = ask(ports, "Are my hours of work averaged when deciding if I get a meal break?", jurisdiction)
    assert topic_of(out) is None and out.status == "refusal"


# 1. The probe of the fault, for a British Columbia worker.
def test_the_bc_averaging_probe_is_answered_from_section_37_not_section_40_2(ports):
    out = ask(ports, PROBE, "CA-BC")
    assert (out.status, out.jurisdiction) == ("answer", "CA-BC")
    assert topic_of(out) == "overtime_averaging"
    assert cited(out)[0] == "bc-esa-1996:s37(1)"
    assert "bc-esa-1996:s40(2)" not in cited(out)


@pytest.mark.parametrize("question", [
    "Can my hours of work be averaged over several weeks for overtime?",
    "My hours of work are averaged over two weeks. When is overtime owed?",
    "Our hours of work may be averaged. After how many hours is overtime owed?",
])
def test_the_statute_wording_hours_of_work_averaged_is_an_averaging_question(ports, question):
    """ON s. 22(2)'s own phrasing ("hours of work may be averaged"); delta check on #91."""
    out = ask(ports, question, "CA-BC")
    assert topic_of(out) == "overtime_averaging"
    assert cited(out)[0] == "bc-esa-1996:s37(1)"
    assert not [s for s in cited(out) if s.startswith("bc-esa-1996:s40")]


# 2. One question per jurisdiction; Canada and Alberta carry their caveat.
@pytest.mark.parametrize("jurisdiction, question, cell", PER_JURISDICTION)
def test_each_jurisdiction_cites_its_averaging_cell_first(ports, jurisdiction, question, cell):
    out = ask(ports, question, jurisdiction)
    assert (out.status, out.jurisdiction) == ("answer", jurisdiction)
    assert topic_of(out) == "overtime_averaging"
    assert cited(out)[:len(cell)] == cell


@pytest.mark.parametrize("jurisdiction, weekly_rule", [("CA-ON", "on-esa-2000:s22(1)"),
                                                       ("CA", "ca-clc-1985:s169(1)")])
def test_the_ontario_and_canada_probe_answers_cite_the_weekly_rule_first(ports, jurisdiction, weekly_rule):
    """Review S1: s. 22(1) and s. 169(1) do not exclude averaging, and the averaging provision
    averages hours for the entitlement they set, so the weekly rule is part of the answer."""
    out = ask(ports, PROBE, jurisdiction)
    assert out.status == "answer" and cited(out)[0] == weekly_rule


def test_the_ontario_probe_answer_quotes_the_44_hour_threshold(ports):
    """s. 22(1)'s own row states the threshold. (CLC s. 169(1)'s row is only its lead-in; the
    40-hour figure is in paragraph (a), a separate row, so the Canada answer cites it unquoted.)"""
    assert "44 hours" in ask(ports, PROBE, "CA-ON").text


def test_the_bc_cell_keeps_section_40_out():
    """BC ESA s. 40(1) and (2) apply only to an employee "not working under an averaging agreement"."""
    import csv
    rows = csv.DictReader((ROOT / "data" / "seed" / "topic_cell_section.csv").open(encoding="utf-8"))
    bc = [r["section_id"] for r in rows if (r["topic"], r["jurisdiction"]) == ("overtime_averaging", "CA-BC")]
    assert not any(s.startswith("bc-esa-1996:s40") for s in bc)


@pytest.mark.parametrize("jurisdiction", ["CA", "CA-AB"])
def test_canada_and_alberta_averaging_answers_carry_their_caveat(ports, jurisdiction):
    question = next(q for j, q, _ in PER_JURISDICTION if j == jurisdiction)
    out = ask(ports, question, jurisdiction)
    assert load_locale("en")[f"caveat.overtime_averaging.{jurisdiction}"] in out.caveats


@pytest.mark.parametrize("jurisdiction", ["CA", "CA-AB"])
def test_the_canada_and_alberta_caveats_quote_only_the_loaded_statute(jurisdiction):
    """DESIGN 5.14 and 5.7: the new sentence about the regulations comes from the loaded text;
    every span it quotes must be in the statute file, as printed. A weekly caveat reused verbatim
    (Alberta, sourced in DECISIONS) is not statute text and is left out of this check."""
    locale = load_locale("en")
    caveat = locale[f"caveat.overtime_averaging.{jurisdiction}"]
    reused = locale[f"caveat.overtime_weekly.{jurisdiction}"]
    if caveat.endswith(reused):
        caveat = caveat[: -len(reused)]
    quotes = re.findall(r"“([^”]+)”|\"([^\"]+)\"", caveat)
    spans = [a or b for a, b in quotes]
    assert spans, "the caveat quotes no words of the Act"
    text = " ".join((ROOT / "data" / "corpus" / f"{STATUTE[jurisdiction]}.txt").read_text(encoding="utf-8").split())
    for span in spans:
        assert " ".join(span.split()) in text, span


def test_the_alberta_averaging_caveat_ends_with_the_weekly_caveat_verbatim():
    """s. 23.1 is in Part 2, Division 4, which the AR 14/97 sentence names (DESIGN 5.14, 5.7)."""
    locale = load_locale("en")
    caveat = locale["caveat.overtime_averaging.CA-AB"]
    weekly = locale["caveat.overtime_weekly.CA-AB"]
    assert caveat.endswith(" " + weekly) and not caveat.startswith(weekly)


# 3. Averaging plus "overtime" plus a daily phrase: one topic, not ambiguous.
def test_averaging_with_overtime_and_a_daily_phrase_lands_in_the_averaging_topic(ports):
    question = "Under our averaging agreement I worked 10 hours a day. How much overtime am I owed?"
    assert classify(question, load_topic_rules("en")) == "overtime_averaging"
    out = ask(ports, question, "CA-BC")
    assert (out.status, out.reason_code) == ("answer", None)
    assert cited(out)[0] == "bc-esa-1996:s37(1)"


# 4. "average" in holiday-pay and termination-pay questions is not averaging of hours.
@pytest.mark.parametrize("question", [
    "What is an average day's pay for a statutory holiday?",
    "How is average weekly pay worked out for termination pay?",
])
def test_average_pay_questions_are_not_averaging_questions(question):
    assert "overtime_averaging" not in topic_set(question, load_topic_rules("en"))


# 5. `refines` takes a list as well as one topic.
RULES = [
    {"topic": "child", "all_of": [], "any_of": ["alpha"], "refines": ["first", "second"]},
    {"topic": "first", "all_of": [], "any_of": ["beta"]},
    {"topic": "second", "all_of": [], "any_of": ["gamma"]},
    {"topic": "narrow", "all_of": [], "any_of": ["delta"], "refines": "first"},
]


def test_a_list_in_refines_removes_every_parent():
    assert topic_set("alpha beta gamma", RULES) == {"child"}
    assert classify("alpha beta gamma", RULES) == "child"


def test_a_string_in_refines_still_removes_its_parent():
    assert topic_set("delta beta", RULES) == {"narrow"}
    assert topic_set("delta beta gamma", RULES) == {"narrow", "second"}
