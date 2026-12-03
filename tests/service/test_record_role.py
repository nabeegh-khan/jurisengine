"""DESIGN 5.10 (amends 5.7 for the page): a role on the employee record refuses NOT_APPLICABLE
through the same exemption table, whatever the question's wording."""
from datetime import date
from pathlib import Path

import pytest

from jurisengine.service.adapters import open_ports
from jurisengine.service.exemptions import RECORD_ROLES, record_exemption
from jurisengine.service.locale import load_locale
from jurisengine.service.pipeline import Request, answer

ROOT = Path(__file__).resolve().parents[2]
QUESTION = "How much overtime is this employee owed this week?"
AS_OF = date(2026, 11, 12)


@pytest.fixture(scope="module")
def ports():
    with open_ports("memory", ROOT / "data" / "corpus", ROOT / "data" / "seed", "en") as p:
        yield p


def ask(ports, role, jurisdiction="CA-ON"):
    return answer(Request(QUESTION, None, None, jurisdiction, AS_OF, role=role), ports, load_locale("en"))


def test_supervisor_on_the_record_refuses_with_the_ontario_regulation(ports):
    out = ask(ports, "supervisor")
    assert (out.status, out.reason_code) == ("refusal", "NOT_APPLICABLE")
    assert [r["citation"] for r in out.exemption_refs] == ["O. Reg. 285/01, s. 8(b)"]
    assert out.text == load_locale("en")["exemption.overtime_weekly.CA-ON"]


def test_no_role_answers(ports):
    out = ask(ports, None)
    assert (out.status, out.jurisdiction) == ("answer", "CA-ON")
    assert out.exemption_refs == []


def test_role_words_follow_each_provision():
    assert record_exemption("superintendent", "overtime_weekly", "CA") is not None
    assert record_exemption("superintendent", "overtime_weekly", "CA-ON") is None
    assert record_exemption("supervisor", "overtime_weekly", "CA") is None  # CLC s. 167(2)(a) says manager or superintendent
    assert record_exemption("manager", "public_holidays", "CA-ON") is None  # only the overtime cells


def test_a_role_outside_the_closed_set_is_an_error():
    assert "supervisor" in RECORD_ROLES and "cashier" not in RECORD_ROLES
    with pytest.raises(ValueError):
        record_exemption("cashier", "overtime_weekly", "CA-ON")


def test_the_question_wording_is_not_needed(ports):
    """The third-person demo question never states a role, so 5.7's text rule alone would answer."""
    assert ask(ports, None).status == "answer"
    assert ask(ports, "manager").reason_code == "NOT_APPLICABLE"


def test_the_role_survives_the_trace_store_round_trip():
    """Replay (5.9) re-runs the stored request; a lost role would turn a refusal into an answer."""
    from jurisengine.service.trace_store import request_from, request_json
    import json
    request = Request(QUESTION, "p-gus", "e-on", None, AS_OF, role="supervisor")
    assert request_from(json.loads(request_json(request))) == request


def test_no_facts_and_no_location_names_the_missing_work_location(ports):
    """DESIGN 5.10: an unresolvable typed location refuses and names the fact, never asks back."""
    out = answer(Request(QUESTION, None, None, None, AS_OF), ports, load_locale("en"))
    assert (out.status, out.reason_code) == ("refusal", "JURISDICTION_UNRESOLVED")
    assert [c["code"] for c in out.clarify] == ["work_location"]


def test_the_same_person_without_the_role_answers_with_the_caveat(ports):
    out = answer(Request(QUESTION, "p-gus", "e-on", None, AS_OF), ports, load_locale("en"))
    assert (out.status, out.jurisdiction) == ("answer", "CA-ON")
    assert out.caveats and out.exemption_refs == []
    refused = answer(Request(QUESTION, "p-gus", "e-on", None, AS_OF, role="supervisor"), ports, load_locale("en"))
    assert refused.reason_code == "NOT_APPLICABLE"
