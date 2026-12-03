"""DESIGN 5.26: on the page path the role comes from the record or the X-User-Role header, never from
the question text. The header is a mock of the auth layer (a verified token in production)."""
import json
import subprocess
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from jurisengine.web.app import create_app

ROOT = Path(__file__).resolve().parents[2]
QUESTION = "Am I owed overtime after 44 hours?"
STATED = "I am a supervisor in Ontario. Am I owed overtime after 44 hours?"
S8B = "O. Reg. 285/01, s. 8(b)"


@pytest.fixture(scope="module")
def client():
    return TestClient(create_app(adapter="memory", fixtures=ROOT / "data" / "corpus", seed=ROOT / "data" / "seed",
                                 records=ROOT / "data" / "demo" / "employees.json"))


def ask(client, question=QUESTION, role=None, **where):
    headers = {"X-User-Role": role} if role is not None else {}
    return client.post("/api/answer", json={"question": question, **(where or {"location": "Ontario"})},
                       headers=headers)


def role_step(body):
    return next((s for s in body["trace"] if s.get("step") == "role"), None)


def test_header_supervisor_is_excluded_and_header_employee_is_answered(client):
    supervisor = ask(client, role="supervisor").json()
    assert (supervisor["status"], supervisor["reason_code"]) == ("refusal", "NOT_APPLICABLE")
    assert [r["citation"] for r in supervisor["exemption_refs"]] == [S8B]
    employee = ask(client, role="employee").json()
    assert (employee["status"], employee["jurisdiction"]) == ("answer", "CA-ON")


def test_question_text_never_changes_the_role_on_the_page(client):
    body = ask(client, question=STATED).json()
    assert body["status"] == "answer", body.get("reason_code")
    assert not any(s.get("step") == "exemption_check" for s in body["trace"])
    assert role_step(body) is None


def test_with_a_record_the_record_decides_and_the_trace_keeps_both(client):
    records = {r["id"]: r for r in json.loads((ROOT / "data" / "demo" / "employees.json").read_text(encoding="utf-8-sig"))}
    supervisor_record = next(i for i, r in records.items() if r["role"] == "supervisor")
    body = ask(client, role="employee", record_id=supervisor_record).json()
    assert (body["status"], body["reason_code"]) == ("refusal", "NOT_APPLICABLE")
    assert role_step(body) == {"step": "role", "role": "supervisor", "source": "record", "header": "employee"}


def test_the_role_step_names_the_header_as_source(client):
    assert role_step(ask(client, role="supervisor").json()) == {"step": "role", "role": "supervisor",
                                                                "source": "header"}


@pytest.mark.parametrize("value", ["admin", "Supervisor", "SUPERVISOR", "", "supervisor,manager"])
def test_an_unknown_header_value_is_refused_before_the_pipeline(client, value):
    assert ask(client, role=value).status_code == 422


def test_the_body_cannot_carry_a_role(client):
    res = client.post("/api/answer", json={"question": QUESTION, "location": "Ontario", "role": "supervisor"})
    assert res.status_code == 422


def test_the_page_never_sends_the_header():
    assert "X-User-Role" not in (ROOT / "src" / "jurisengine" / "web" / "page.html").read_text(encoding="utf-8")


def test_the_demo_script_shows_the_three_outcomes():
    out = subprocess.run([sys.executable, str(ROOT / "scripts" / "demo" / "demo_role.py")], cwd=ROOT,
                         capture_output=True, text=True, timeout=120)
    assert out.returncode == 0, out.stderr
    lines = out.stdout.strip().splitlines()
    assert len(lines) == 3
    assert "X-User-Role: employee" in lines[0] and "answer" in lines[0]
    assert "X-User-Role: supervisor" in lines[1] and "NOT_APPLICABLE" in lines[1] and S8B in lines[1]
    assert "no header" in lines[2] and "answer" in lines[2]


# Blind pass 1 on #171 (15 Nov).

def test_a_stored_page_trace_keeps_where_the_role_came_from(client):
    body = ask(client, role="supervisor").json()
    stored = client.get(f"/api/trace/{body['trace_id']}").json()["request"]
    assert stored["stated_roles"] is False
    assert stored["role_step"] == {"step": "role", "role": "supervisor", "source": "header"}


def test_two_role_headers_are_refused(client):
    res = client.post("/api/answer", json={"question": QUESTION, "location": "Ontario"},
                      headers=[("X-User-Role", "employee"), ("X-User-Role", "supervisor")])
    assert res.status_code == 422


@pytest.mark.parametrize("value", ["manager", "managerial", "supervisory", "superintendent"])
def test_every_record_role_word_is_accepted_as_a_header(client, value):
    assert ask(client, role=value).status_code == 200


def test_a_record_with_no_role_is_traced_as_no_role_not_as_employee(client):
    body = ask(client, role="supervisor", record_id="on-worker").json()
    assert body["status"] == "answer"
    assert role_step(body) == {"step": "role", "role": None, "source": "record", "header": "supervisor"}


# Blind pass 2 on #171 (15 Nov): both branches and old traces.

def test_with_a_record_question_text_never_changes_the_role(client):
    body = ask(client, question=STATED, record_id="on-worker").json()
    assert body["status"] == "answer", body.get("reason_code")
    assert not any(s.get("step") == "exemption_check" for s in body["trace"])


def test_a_trace_stored_before_5_26_reads_as_5_7_on_with_no_role_step():
    from jurisengine.service.trace_store import request_from
    old = {"question": STATED, "person_id": "p-ana", "employer_id": "e-on", "jurisdiction": None,
           "as_of": "2026-11-12", "period_from": None, "role": None}
    request = request_from(old)
    assert request.stated_roles is True and request.role_step is None
