"""The response carries clarifying facts and honours the question's period (DESIGN 5.3)."""
from datetime import date

from jurisengine.checks.locales import check_locales
from jurisengine.reference import CLARIFY_CODES, REASON_CODES
from jurisengine.service.facts import Employment, Facts, Presence
from jurisengine.service.locale import load_locale
from jurisengine.service.pipeline import Request, answer
from jurisengine.service.scope_rules import CLARIFY, NO_WORK_CLARIFY

from test_pipeline import AS_OF, FakePorts, ask

START = date(2025, 1, 1)


def three_province_worker():
    jobs = (Employment("CA-QC", False, None, START, None),
            Employment("CA-ON", False, "CA-ON", START, None),
            Employment("CA-BC", False, None, START, None))
    presence = (Presence("CA-ON", "head_office", START, None),)
    return {("p1", "e1"): Facts(jobs, (), presence)}


def test_unresolved_refusal_lists_each_clarifying_fact_with_its_locale_text():
    out = ask(FakePorts(facts_by_person=three_province_worker()), person="p1", employer="e1")
    assert out.reason_code == "JURISDICTION_UNRESOLVED"
    locale = load_locale("en")
    assert [c["code"] for c in out.clarify] == ["on_home_base", "bc_connection", "qc_employer_presence"]
    assert all(c["text"] == locale[f"clarify.{c['code']}"] for c in out.clarify)


def test_answers_and_other_refusals_have_no_clarify():
    ontario = {("p1", "e1"): Facts((Employment("CA-ON", False, "CA-ON", START, None),), (), ())}
    assert ask(FakePorts(facts_by_person=ontario), person="p1", employer="e1").clarify == []
    assert ask(FakePorts(cells={("overtime_weekly", "CA-ON"): "not_applicable"}),
               jurisdiction="CA-ON").clarify == []


def test_period_from_widens_the_work_set_to_the_week():
    week = (Employment("CA-ON", False, "CA-ON", date(2026, 11, 9), date(2026, 11, 12)),
            Employment("CA-BC", False, None, date(2026, 11, 12), date(2026, 11, 13)))
    ports = FakePorts(facts_by_person={("p1", "e1"): Facts(week, (), ())})
    day = Request("Overtime this week?", "p1", "e1", None, AS_OF)
    whole_week = Request("Overtime this week?", "p1", "e1", None, AS_OF, date(2026, 11, 9))
    assert answer(day, ports, load_locale("en")).jurisdiction == "CA-BC"
    assert answer(whole_week, ports, load_locale("en")).reason_code == "JURISDICTION_UNRESOLVED"


def test_clarify_codes_are_one_closed_set():
    assert set(CLARIFY.values()) | {NO_WORK_CLARIFY} == set(CLARIFY_CODES)


def test_locale_check_requires_every_clarify_key():
    snapshot = {"reason_code": [{"code": c} for c in REASON_CODES]}
    strings = {f"reason.{c}": "x" for c in REASON_CODES}
    problems = check_locales(snapshot, {"en": strings})
    assert {f"locale en: missing clarify.{c}" for c in CLARIFY_CODES} <= set(problems)
    assert check_locales(snapshot, {"en": load_locale("en")}) == []
