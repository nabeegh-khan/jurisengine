"""DESIGN 5.7, lead-in (#63): a stated role after a closed list of filler words is refused as the
plain statement is; any other lead-in, a typo or a place prefix is answered with the caveat."""
from datetime import date
from pathlib import Path

import pytest

from jurisengine.service.locale import load_locale
from jurisengine.service.memory_ports import MemoryPorts
from jurisengine.service.pipeline import Request, answer

ROOT = Path(__file__).resolve().parents[2]
AS_OF = date(2026, 11, 12)
OWN = "Am I owed overtime after 44 hours in a week?"


@pytest.fixture(scope="module")
def ports():
    return MemoryPorts.from_files(sorted((ROOT / "data" / "corpus").glob("*.txt")), ROOT / "data" / "seed", "en")


def ask(ports, question):
    return answer(Request(question, "p-ana", "e-on", None, AS_OF), ports, load_locale("en"))


@pytest.mark.parametrize("question", [
    "Quick question: i am a manager. " + OWN,          # the simulation's two variants (#63)
    "hi, so um i am a manager. am i owed overtime after 44 hours in a week?",
    "Hello, I am a supervisor. " + OWN,
    "Ok so I'm a manager. " + OWN,
    "Well, um, uh I am a manager. " + OWN,
])
def test_a_filler_lead_in_before_a_stated_role_is_refused(ports, question):
    out = ask(ports, question)
    assert (out.status, out.reason_code) == ("refusal", "NOT_APPLICABLE")


@pytest.mark.parametrize("question", [
    "My boss says I am a manager. " + OWN,
    "As my manager told me, I am a manager. " + OWN,
    "So my employee is a manager. " + OWN,
    "Hi, my coworker is a manager. " + OWN,
    "Quick question: I am a manager in Quebec. " + OWN,
    "In British Columbia: I am a manager. " + OWN,      # place prefix: caveat, as before
    "Quick question: I am a managr. " + OWN,             # typo: caveat, as before
    "Hi hi hi hi I am a manager. " + OWN,                # more than three lead-in words
])
def test_other_lead_ins_are_answered_with_the_caveat(ports, question):
    out = ask(ports, question)
    assert out.status == "answer"
    assert out.caveats
