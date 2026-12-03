"""check_questions, check_events, check_locales (DESIGN section 4, checks 2-4)."""
from datetime import date

from jurisengine.checks import check_events, check_locales, check_questions

JURISDICTIONS = [{"code": c} for c in ("CA", "CA-ON", "CA-QC", "CA-BC")]
SECTIONS = [{"id": "on-act:s1", "jurisdiction": "CA-ON"}]


def q(qid, jur="CA-ON", expected="answer", reason=None, person=None, employer=None):
    return {"id": qid, "jurisdiction": jur, "expected": expected, "expected_reason": reason,
            "person_id": person, "employer_id": employer}


def qsnap(questions, question_section=(), question_scope=()):
    return {"jurisdiction": JURISDICTIONS, "section": SECTIONS, "question": questions,
            "question_section": list(question_section), "question_scope": list(question_scope)}


def test_clean_questions_pass():
    snap = qsnap([q("q1"), q("q2", jur=None, expected="refusal",
                             reason="JURISDICTION_UNRESOLVED", person="p1", employer="m1")],
                 question_section=[{"question_id": "q1", "section_id": "on-act:s1"}],
                 question_scope=[{"question_id": "q2", "instrument_id": "on-act"}])
    assert check_questions(snap) == []


def test_unknown_jurisdiction_is_a_problem():
    assert check_questions(qsnap([q("q1", jur="CA-XX")])) == [
        "question q1: unknown jurisdiction CA-XX"]


def test_unresolved_question_needs_facts_and_scope_and_no_sections():
    snap = qsnap([q("q2", jur=None, expected="refusal", reason="JURISDICTION_UNRESOLVED")],
                 question_section=[{"question_id": "q2", "section_id": "on-act:s1"}])
    assert check_questions(snap) == [
        "question q2: unresolved case needs person_id and employer_id",
        "question q2: unresolved case has no question_scope row",
        "question q2: unresolved case lists 1 expected section(s)",
    ]


def test_null_jurisdiction_outside_unresolved_is_a_problem():
    assert check_questions(qsnap([q("q3", jur=None, expected="refusal", reason="NO_SUPPORT")])) == [
        "question q3: no jurisdiction but not a JURISDICTION_UNRESOLVED case"]


def test_expected_section_must_resolve():
    snap = qsnap([q("q1")], question_section=[{"question_id": "q1", "section_id": "on-act:s9"}])
    assert check_questions(snap) == ["question q1: expected section on-act:s9 does not exist"]


def test_refusal_needs_a_reason():
    assert check_questions(qsnap([q("q4", expected="refusal")])) == [
        "question q4: refusal without a reason code"]


def ev(eid, start, end=None, person="p1", employer="m1", location="l1", kind="hire"):
    return {"id": eid, "person_id": person, "employer_id": employer, "location_id": location,
            "kind": kind, "effective_from": date(*start),
            "effective_to": date(*end) if end else None}


def res(kind, start, end=None, person="p1"):
    return {"person_id": person, "jurisdiction": "CA-ON", "kind": kind,
            "effective_from": date(*start), "effective_to": date(*end) if end else None}


def esnap(events, residences=None, locations=None):
    return {
        "location": locations or [{"id": "l1", "jurisdiction": "CA-ON",
                                   "exists_from": date(2019, 1, 1), "exists_to": None}],
        "employment_event": events,
        "person_residence": residences if residences is not None else [
            res("residence", (2019, 1, 1)), res("domicile", (2019, 1, 1))],
    }


def test_clean_events_pass():
    snap = esnap([ev("e1", (2020, 1, 1), (2021, 1, 1)),
                  ev("e2", (2021, 1, 1), kind="transfer")])
    assert check_events(snap) == []


def test_overlapping_intervals_at_one_location_are_a_problem():
    snap = esnap([ev("e1", (2020, 1, 1), (2021, 1, 1)), ev("e2", (2020, 6, 1))])
    assert check_events(snap) == ["events e1 and e2 overlap for p1/m1/l1"]


def test_location_listed_twice_with_different_jurisdictions_is_a_problem():
    locs = [{"id": "l1", "jurisdiction": "CA-ON", "exists_from": date(2019, 1, 1), "exists_to": None},
            {"id": "l1", "jurisdiction": "CA-BC", "exists_from": date(2019, 1, 1), "exists_to": None}]
    assert "location l1: 2 jurisdictions (CA-BC, CA-ON)" in check_events(esnap([], locations=locs))


def test_event_outside_location_existence_is_a_problem():
    locs = [{"id": "l1", "jurisdiction": "CA-ON", "exists_from": date(2020, 6, 1),
             "exists_to": date(2022, 1, 1)}]
    snap = esnap([ev("e1", (2020, 1, 1)), ev("e2", (2021, 1, 1), (2023, 1, 1), location="l1", employer="m2")],
                 locations=locs)
    assert check_events(snap) == [
        "event e1: starts before location l1 exists (2020-06-01)",
        "event e1: runs past location l1's end (2022-01-01)",
        "event e2: runs past location l1's end (2022-01-01)",
    ]


def test_employment_start_needs_residence_and_domicile():
    snap = esnap([ev("e1", (2020, 1, 1))], residences=[res("residence", (2019, 1, 1))])
    assert check_events(snap) == ["event e1: no domicile record for p1 on 2020-01-01"]


def test_locales_complete_pass():
    locales = {"en": {"reason.NO_SUPPORT": "x", "answer.intro": "y"},
               "fr": {"reason.NO_SUPPORT": "x", "answer.intro": "y"}}
    codes = [{"code": "NO_SUPPORT"}]
    assert check_locales({"reason_code": codes}, locales) == []


def test_missing_reason_code_and_template_key_are_problems():
    locales = {"en": {"reason.NO_SUPPORT": "x", "answer.intro": "y"},
               "fr": {"reason.NO_SUPPORT": "x"}}
    codes = [{"code": "NO_SUPPORT"}, {"code": "NOT_COVERED"}]
    assert check_locales({"reason_code": codes}, locales) == [
        "locale en: missing reason.NOT_COVERED",
        "locale fr: missing answer.intro",
        "locale fr: missing reason.NOT_COVERED",
    ]
