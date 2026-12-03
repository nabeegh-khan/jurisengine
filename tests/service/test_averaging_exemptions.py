"""DESIGN 5.14, review of #91: an excluded role refuses on an averaging question as on a weekly
one (E1); `averaged over` is not a term (S2); reused texts equal their weekly originals (S3)."""
from datetime import date
from pathlib import Path

import pytest

from jurisengine.service.exemptions import EXEMPTIONS
from jurisengine.service.locale import load_locale
from jurisengine.service.memory_ports import MemoryPorts
from jurisengine.service.pipeline import Request, answer
from jurisengine.service.topics import classify, load_topic_rules

ROOT = Path(__file__).resolve().parents[2]
AS_OF = date(2026, 11, 12)
PROBE = "We have an averaging agreement. After how many hours is overtime owed?"
WORKERS = {"CA-ON": ("p-ana", "e-on", "supervisor"), "CA-BC": ("p-ben", "e-bc", "manager"),
           "CA": ("p-chen", "e-bank", "manager")}


@pytest.fixture(scope="module")
def ports():
    return MemoryPorts.from_files(sorted((ROOT / "data" / "corpus").glob("*.txt")), ROOT / "data" / "seed", "en")


def ask(ports, question, jurisdiction, role=None):
    person, employer, _ = WORKERS.get(jurisdiction, ("p-abw", "e-abw", None))
    return answer(Request(question, person, employer, None, AS_OF, role=role), ports, load_locale("en"))


# E1: the record's role refuses as it does on the weekly cell.
@pytest.mark.parametrize("jurisdiction", ["CA-ON", "CA-BC", "CA"])
def test_an_excluded_record_role_refuses_the_averaging_probe(ports, jurisdiction):
    out = ask(ports, PROBE, jurisdiction, role=WORKERS[jurisdiction][2])
    assert (out.status, out.reason_code) == ("refusal", "NOT_APPLICABLE")
    weekly_ref = EXEMPTIONS[("overtime_weekly", jurisdiction)][0]
    assert out.exemption_refs == [weekly_ref]
    assert out.text == load_locale("en")[f"exemption.overtime_weekly.{jurisdiction}"]


@pytest.mark.parametrize("jurisdiction", ["CA-ON", "CA-BC", "CA"])
def test_without_an_excluded_role_the_averaging_probe_is_answered(ports, jurisdiction):
    assert ask(ports, PROBE, jurisdiction).status == "answer"


def test_alberta_has_no_averaging_exemption_entry():
    assert ("overtime_averaging", "CA-AB") not in EXEMPTIONS


def test_a_stated_role_with_an_averaging_question_is_answered_not_refused(ports):
    """The stated-role pattern (DESIGN 5.7) allows only a closed list of second sentences, none
    naming averaging, so a stated role plus averaging is answered with the caveat; the pattern is
    not loosened. Only the record's role refuses on this topic."""
    out = ask(ports, "I am a supervisor in Ontario. Am I owed overtime under our averaging agreement?", "CA-ON")
    assert out.status == "answer"


def test_the_demo_page_refuses_the_on_supervisor_record_on_the_averaging_probe():
    from fastapi.testclient import TestClient
    from jurisengine.web.app import create_app
    client = TestClient(create_app(adapter="memory", fixtures=ROOT / "data" / "corpus",
                                   seed=ROOT / "data" / "seed",
                                   records=ROOT / "data" / "demo" / "employees.json"))
    body = client.post("/api/answer", json={"question": PROBE, "record_id": "on-supervisor"}).json()
    assert (body["status"], body["reason_code"]) == ("refusal", "NOT_APPLICABLE")
    assert [r["citation"] for r in body["exemption_refs"]] == ["O. Reg. 285/01, s. 8(b)"]
    assert body["amount"] is None


# S2: `averaged over` alone no longer places a question in the topic.
def test_a_tips_question_with_averaged_over_is_no_support_again(ports):
    out = ask(ports, "My employer averaged over the last 3 months the tips. Is that legal?", "CA-ON")
    assert (out.status, out.reason_code) == ("refusal", "NO_SUPPORT")


def test_hours_are_averaged_over_still_lands_in_the_topic():
    question = "My hours are averaged over two weeks. When is overtime owed?"
    assert classify(question, load_topic_rules("en")) == "overtime_averaging"


def test_averaged_over_is_not_a_rule_term():
    rule = next(r for r in load_topic_rules("en") if r["topic"] == "overtime_averaging")
    assert "averaged over" not in rule["any_of"]


# S3: texts reused word for word.
@pytest.mark.parametrize("jurisdiction", ["CA-ON", "CA-BC"])
def test_the_ontario_and_bc_averaging_caveats_equal_their_weekly_caveats(jurisdiction):
    locale = load_locale("en")
    assert locale[f"caveat.overtime_averaging.{jurisdiction}"] == locale[f"caveat.overtime_weekly.{jurisdiction}"]


@pytest.mark.parametrize("jurisdiction", ["CA-ON", "CA-BC", "CA"])
def test_the_averaging_exemption_strings_and_entries_equal_the_weekly_ones(jurisdiction):
    locale = load_locale("en")
    assert locale[f"exemption.overtime_averaging.{jurisdiction}"] == locale[f"exemption.overtime_weekly.{jurisdiction}"]
    assert EXEMPTIONS[("overtime_averaging", jurisdiction)] == EXEMPTIONS[("overtime_weekly", jurisdiction)]
