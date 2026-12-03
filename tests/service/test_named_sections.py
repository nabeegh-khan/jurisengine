"""DESIGN 5.15 (#92): a question that names a section the governing Act does not have in force is
refused NO_SUPPORT, naming the number, before the topic step."""
import json
from datetime import date
from pathlib import Path

import pytest

from jurisengine.service.locale import load_locale
from jurisengine.service.memory_ports import MemoryPorts
from jurisengine.service.named_sections import named_sections
from jurisengine.service.pipeline import Request, answer

ROOT = Path(__file__).resolve().parents[2]
AS_OF = date(2026, 11, 12)
PROBE = "What does section {} of the Employment Standards Act say about overtime?"


@pytest.fixture(scope="module")
def ports():
    return MemoryPorts.from_files(sorted((ROOT / "data" / "corpus").glob("*.txt")), ROOT / "data" / "seed", "en")


def ask(ports, question, person="p-ana", employer="e-on"):
    return answer(Request(question, person, employer, None, AS_OF), ports, load_locale("en"))


def steps(outcome):
    return [s["step"] for s in outcome.trace]


# 1. The probe.
def test_section_999_of_the_ontario_act_is_refused_naming_the_number(ports):
    out = ask(ports, PROBE.format(999))
    assert (out.status, out.reason_code, out.jurisdiction) == ("refusal", "NO_SUPPORT", "CA-ON")
    assert "999" in out.text
    assert out.citations == []
    sections = next(s for s in out.trace if s["step"] == "sections")
    assert sections["absent"] == ["999"]
    assert "retrieve" not in steps(out) and "topic" not in steps(out)


# 2. A section that exists is answered as before, with no sections step.
def test_section_22_is_answered_with_no_sections_step(ports):
    out = ask(ports, PROBE.format(22))
    assert out.status == "answer"
    assert "sections" not in steps(out)


# 3. Reading references.
@pytest.mark.parametrize("question, numbers", [
    ("What does section 22 say?", ["22"]),
    ("What does Section 22(1) say?", ["22"]),
    ("Under s. 22 am I owed overtime?", ["22"]),
    ("Do ss. 22 and 999 apply?", ["22", "999"]),
    ("Do sections 22, 23 or 999 apply?", ["22", "23", "999"]),
    ("Read sec. 47.1 for me.", []),  # "sec." is not read (verifier of #109)
    ("What is in section 74.14(1)(b)?", ["74.14"]),
    ("I work after 44 hours.", []),
    ("We have 22 employees.", []),
    ("My job is 22 hours a week, see section", []),
])
def test_section_references_are_read_from_the_question(question, numbers):
    assert named_sections(question) == numbers


# 4. The lookup is by the governing jurisdiction's instruments.
def test_a_section_only_another_jurisdiction_has_is_absent(ports):
    assert ports.lookup("bc-esa-1996:s30.1") is not None  # the premise: BC has s. 30.1, Ontario not
    assert ports.lookup("on-esa-2000:s30.1") is None
    out = ask(ports, PROBE.format("30.1"))
    assert (out.status, out.reason_code) == ("refusal", "NO_SUPPORT")
    assert next(s for s in out.trace if s["step"] == "sections")["absent"] == ["30.1"]


# 5. Not covered or unresolved: the earlier refusal stands and the check does not run.
@pytest.mark.parametrize("person, employer, code", [
    ("p-eve", "e-qc", "NOT_COVERED"),
    ("p-dev", "e-on", "JURISDICTION_UNRESOLVED"),
])
def test_earlier_refusals_stand_and_the_check_does_not_run(ports, person, employer, code):
    out = ask(ports, PROBE.format(999), person, employer)
    assert out.reason_code == code
    assert "sections" not in steps(out)


# 7. The new locale key.
def test_the_english_locale_has_the_absent_section_text():
    strings = json.loads((ROOT / "locales" / "en.json").read_text(encoding="utf-8"))
    assert "{sections}" in strings["absent_section"]


# Verifier of PR #109: an abbreviation ending in "s." and "sec." for "second" are not sections;
# a singular keyword reads one number; the in-force rule is the validator's.
@pytest.mark.parametrize("question, numbers", [
    ("I moved from the U.S. 200 days ago. Am I owed overtime?", []),
    ("Wait a sec. 500 hours is a lot of overtime, right?", []),
    ("Under section 22 and after 44 hours, am I owed overtime?", ["22"]),
    ("Does section 22 and 44 hours a week mean overtime?", ["22"]),  # singular: no list (delta check)
])
def test_abbreviations_and_singular_keywords(question, numbers):
    assert named_sections(question) == numbers


def ref(start, end=None):
    from jurisengine.service.validator import SectionRef
    return SectionRef("x:s1", "CA-ON", start, end)


@pytest.mark.parametrize("found, absent", [
    (ref(date(2026, 1, 1)), []),                          # in force
    (ref(date(2027, 1, 1)), ["1"]),                       # not yet in force
    (ref(date(2020, 1, 1), date(2026, 11, 12)), ["1"]),  # ended on the as-of date
    (ref(date(2020, 1, 1), date(2026, 11, 13)), []),     # ends the day after
    (None, ["1"]),                                        # no such section
    (ref(date(2026, 11, 12)), []),                        # starts on the as-of date: in force
    (ref(None), ["1"]),                                   # no start date: not in force
])
def test_the_in_force_rule_is_the_validators(found, absent):
    from jurisengine.service.named_sections import absent_sections
    assert absent_sections(["1"], ["x"], lambda _id: found, AS_OF) == absent
