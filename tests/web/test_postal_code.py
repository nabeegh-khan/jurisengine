"""DESIGN 5.28: a typed postal code decides the jurisdiction by its first letter (Canada Post's table,
read 15 Nov 2026); a place name is never looked up; X (Northwest Territories/Nunavut) asks back."""
import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from jurisengine.web.app import create_app
from jurisengine.web.postal import jurisdiction_of_postal_code

ROOT = Path(__file__).resolve().parents[2]
QUESTION = "Am I owed overtime after 44 hours?"
LOCALE = json.loads((ROOT / "locales" / "en.json").read_text(encoding="utf-8"))
TABLE = {"A": "CA-NL", "B": "CA-NS", "C": "CA-PE", "E": "CA-NB", "G": "CA-QC", "H": "CA-QC", "J": "CA-QC",
         "K": "CA-ON", "L": "CA-ON", "M": "CA-ON", "N": "CA-ON", "P": "CA-ON", "R": "CA-MB", "S": "CA-SK",
         "T": "CA-AB", "V": "CA-BC", "Y": "CA-YT"}


@pytest.fixture(scope="module")
def client():
    return TestClient(create_app(adapter="memory", fixtures=ROOT / "data" / "corpus", seed=ROOT / "data" / "seed",
                                 records=ROOT / "data" / "demo" / "employees.json"))


def ask(client, location):
    return client.post("/api/answer", json={"question": QUESTION, "location": location}).json()


@pytest.mark.parametrize("letter", sorted(TABLE))
def test_each_first_letter_maps_as_canada_post_says(letter):
    for code in (f"{letter}1A 1A1", f"{letter}1A1A1", f"{letter}0B", f" {letter.lower()}1a 1a1 "):
        assert jurisdiction_of_postal_code(code) == TABLE[letter], code


@pytest.mark.parametrize("text", ["X1A 2N4", "X0A", "Kingston", "Port Elgin", "D1A 1A1", "K1A 0B", "K1A-0B1", ""])
def test_x_and_non_codes_resolve_to_nothing(text):
    assert jurisdiction_of_postal_code(text) is None


@pytest.mark.parametrize("code, jurisdiction, status", [("K1A 0B1", "CA-ON", "answer"), ("V6B 1A1", "CA-BC", "answer"),
                                                        ("H2X 1Y4", "CA-QC", "refusal")])
def test_a_typed_postal_code_decides_the_jurisdiction(client, code, jurisdiction, status):
    body = ask(client, code)
    assert (body["status"], body["jurisdiction"]) == (status, jurisdiction)
    if status == "refusal":
        assert body["reason_code"] == "NOT_COVERED"
    assert body["location_hint"] is None


def test_an_x_code_asks_for_the_territory(client):
    body = ask(client, "X1A 2N4")
    assert (body["status"], body["reason_code"]) == ("refusal", "JURISDICTION_UNRESOLVED")
    assert body["location_hint"] == LOCALE["hint.territory_x"]


@pytest.mark.parametrize("place", ["Port Elgin", "Kingston"])
def test_a_place_name_never_resolves_and_asks_for_the_postal_code(client, place):
    body = ask(client, place)
    assert (body["status"], body["reason_code"]) == ("refusal", "JURISDICTION_UNRESOLVED")
    assert [c["code"] for c in body["clarify"]] == ["work_location"]
    assert body["location_hint"] == LOCALE["hint.postal_code"]


def test_guard_the_closed_names_and_the_record_path_are_unchanged(client):
    assert ask(client, "Ontario")["jurisdiction"] == "CA-ON"
    body = client.post("/api/answer", json={"question": QUESTION, "record_id": "bc-worker"}).json()
    assert body["jurisdiction"] == "CA-BC" and body["location_hint"] is None


# Blind pass 1 on #173 (15 Nov).

@pytest.mark.parametrize("text", ["K١A ١B١", "K１A"])
def test_only_ascii_digits_make_a_postal_code(text):
    assert jurisdiction_of_postal_code(text) is None


def test_an_x_code_asks_back_for_the_work_location(client):
    body = ask(client, "X1A 2N4")
    assert [c["code"] for c in body["clarify"]] == ["work_location"]


# Blind pass 2 on #173 (15 Nov).

@pytest.mark.parametrize("text", ["ſ4p 3y2", "K1A\t0B1", "K1A  0B1", "K1A 0B1"])
def test_non_ascii_letters_and_odd_spacing_are_not_codes(text):
    # long s upper-cases to ASCII "S"; tab, double space and a non-breaking space are not "one space or none"
    assert jurisdiction_of_postal_code(text) is None


def test_one_answer_response_carries_both_the_card_and_the_hint_field(client):
    body = ask(client, "K1A 0B1")
    assert body["status"] == "answer" and body["card"]["citations"] and body["location_hint"] is None
