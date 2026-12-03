"""DESIGN 5.30 rule 1: a clarifying fact answered on the record settles the candidate that asked
for it, and nothing else."""
from datetime import date

from jurisengine.service.facts import Employment, Facts, Presence
from jurisengine.service.resolver import resolve

AS_OF = date(2026, 11, 12)
START = date(2025, 1, 1)


def week(employer_in):
    """Work in Toronto and Montreal in the same period; the employer's head office where given."""
    jobs = (Employment("CA-ON", False, "CA-ON", START, None), Employment("CA-QC", False, None, START, None))
    return Facts(jobs, (), (Presence(employer_in, "head_office", START, None),))


def test_without_answers_an_ontario_employer_split_week_asks_for_the_home_base():
    r = resolve(week("CA-ON"), AS_OF)
    assert r.reason == "JURISDICTION_UNRESOLVED"
    assert r.clarify == ("on_home_base", "qc_employer_presence")


def test_home_base_in_ontario_and_no_quebec_establishment_resolves_to_ontario():
    r = resolve(week("CA-ON"), AS_OF, answered=(("on_home_base", True), ("qc_employer_presence", False)))
    assert (r.jurisdiction, r.reason) == ("CA-ON", None)
    assert r.answered == (("on_home_base", True), ("qc_employer_presence", False))


def test_home_base_answered_but_quebec_presence_open_still_asks_for_it():
    r = resolve(week("CA-ON"), AS_OF, answered=(("on_home_base", True),))
    assert r.reason == "JURISDICTION_UNRESOLVED"
    assert r.clarify == ("qc_employer_presence",)


def test_quebec_employer_with_home_base_outside_ontario_resolves_to_quebec():
    r = resolve(week("CA-QC"), AS_OF, answered=(("on_home_base", False),))
    assert (r.jurisdiction, r.reason) == ("CA-QC", None)
    assert r.considered == ("qc_als_s2",)
    assert r.answered == (("on_home_base", False),)


def test_an_answer_never_overrides_a_rule_that_already_applies():
    only_ontario = Facts((Employment("CA-ON", False, "CA-ON", START, None),), (),
                         (Presence("CA-ON", "head_office", START, None),))
    r = resolve(only_ontario, AS_OF, answered=(("on_home_base", False),))
    assert (r.jurisdiction, r.reason) == ("CA-ON", None)
    assert r.answered == ()  # the answer settled nothing, so none is recorded


def test_two_statutes_applying_stay_refused_with_no_question():
    # 5.3 rule 3, dual jurisdiction: Quebec applies (employer in Quebec) and the home base puts
    # Ontario in too; no provincial fact picks one, so nothing is asked
    r = resolve(week("CA-QC"), AS_OF, answered=(("on_home_base", True),))
    assert r.reason == "JURISDICTION_UNRESOLVED"
    assert set(r.considered) == {"work_location", "qc_als_s2"} and r.clarify == ()


def test_no_answers_keeps_every_existing_resolution():
    assert resolve(week("CA-ON"), AS_OF) == resolve(week("CA-ON"), AS_OF, answered=())
