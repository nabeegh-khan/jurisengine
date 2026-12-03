"""DESIGN 5.14, test 6 (second half): the demo page computes no amount for an averaging
question; the weekly amount belongs to `overtime_weekly` only (DESIGN 5.10)."""
from pathlib import Path

from fastapi.testclient import TestClient

from jurisengine.web.app import create_app

ROOT = Path(__file__).resolve().parents[2]
PROBE = "We have an averaging agreement. After how many hours is overtime owed?"


def test_the_averaging_probe_gets_an_answer_and_no_amount():
    client = TestClient(create_app(adapter="memory", fixtures=ROOT / "data" / "corpus",
                                   seed=ROOT / "data" / "seed",
                                   records=ROOT / "data" / "demo" / "employees.json"))
    body = client.post("/api/answer", json={"question": PROBE, "record_id": "bc-worker"}).json()
    assert (body["status"], body["jurisdiction"]) == ("answer", "CA-BC")
    assert body["citations"][0]["section_id"] == "bc-esa-1996:s37(1)"
    assert body["amount"] is None
