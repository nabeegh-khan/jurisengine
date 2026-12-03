"""DESIGN 5.27: the presentation-first demo page. Prepared questions come from data/demo/prepared.json
through /api/prepared, and every entry is run through the API so a drift fails here, not on stage."""
import json
import re
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from jurisengine.web.app import create_app

ROOT = Path(__file__).resolve().parents[2]
PAGE = (ROOT / "src" / "jurisengine" / "web" / "page.html").read_text(encoding="utf-8")
PREPARED = json.loads((ROOT / "data" / "demo" / "prepared.json").read_text(encoding="utf-8"))
RECORDS = {r["id"] for r in json.loads((ROOT / "data" / "demo" / "employees.json").read_text(encoding="utf-8-sig"))}


@pytest.fixture(scope="module")
def client():
    return TestClient(create_app(adapter="memory", fixtures=ROOT / "data" / "corpus", seed=ROOT / "data" / "seed",
                                 records=ROOT / "data" / "demo" / "employees.json"))


def test_the_title_is_jurisengine_with_the_slogan_small_beneath():
    body = PAGE[PAGE.index("<main>"):]
    assert re.search(r"<h1[^>]*>JurisEngine</h1>\s*<p class=\"slogan\">Jurisdiction, engineered\.</p>", body)
    slogan = float(re.search(r"\.slogan\s*\{[^}]*font-size:\s*([\d.]+)rem", PAGE).group(1))
    title = float(re.search(r"h1\s*\{[^}]*font-size:\s*([\d.]+)rem", PAGE).group(1))
    assert slogan < title


def test_the_api_serves_the_prepared_list(client):
    assert client.get("/api/prepared").json() == PREPARED
    assert {"overtime-46h-on", "overtime-46h-ab", "supervisor-on", "worker-on", "non-compete-on",
            "non-compete-bc", "out-of-scope", "explain-s67-2", "validator-check",
            "split-week-on", "split-week-three", "remote-qc"} == {p["id"] for p in PREPARED}  # 5.30 (a), (e), (f); 5.31


@pytest.mark.parametrize("entry", PREPARED, ids=lambda p: p["id"])
def test_every_prepared_question_gives_its_expected_outcome(client, entry, monkeypatch):
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    where = {"record_id": entry["record_id"]} if "record_id" in entry else {"location": entry["location"]}
    if "record_id" in entry:
        assert entry["record_id"] in RECORDS
    body = client.post("/api/answer", json={"question": entry["question"], **where}).json()
    assert (body["status"], body["jurisdiction"], body["reason_code"]) == (
        entry["expect"]["status"], entry["expect"]["jurisdiction"], entry["expect"]["reason_code"])


def test_the_page_fills_the_prepared_dropdown_from_the_api():
    assert '<select id="prepared"' in PAGE and 'fetch("/api/prepared")' in PAGE


def test_the_question_box_is_large_with_a_focus_rule():
    size = float(re.search(r"#question\s*\{[^}]*font-size:\s*([\d.]+)rem", PAGE).group(1))
    assert size >= 1.5
    assert re.search(r"#question:focus\s*\{", PAGE)


@pytest.mark.parametrize("needle", ["<audio", "speechSynthesis", "AudioContext", "Notification", "vibrate", ":hover"])
def test_guard_no_sound_speech_notification_or_hover(needle):
    assert needle not in PAGE



# Blind pass 1 on #172 (15 Nov).

def _function(name):
    start = PAGE.index(f"function {name}(")
    return PAGE[start:PAGE.index("\n}\n", start)]


def test_choosing_an_entry_fills_the_question_and_the_record_or_location():
    body = _function("choosePrepared")
    for needle in ('$("question").value = p.question', '$("record").value = p.record_id || ""',
                   '$("location").value = p.location || ""', '$("location").disabled = !!$("record").value'):
        assert needle in body, needle
    assert '$("prepared").addEventListener("change", choosePrepared)' in PAGE


def test_editing_after_choosing_resets_the_dropdown_so_the_same_entry_can_be_chosen_again():
    for control in ("question", "record", "location"):
        assert f'$("{control}").addEventListener("input", resetPrepared)' in PAGE or \
               f'$("{control}").addEventListener("change", resetPrepared)' in PAGE, control
    assert '$("prepared").value = ""' in _function("resetPrepared")


def test_a_failed_prepared_list_says_so_on_the_page():
    body = _function("loadPrepared")
    assert "catch" in body and "Prepared questions could not be loaded" in body


def test_the_root_font_size_makes_every_rem_size_projector_sized():
    assert re.search(r"html\s*\{[^}]*font-size:\s*20px", PAGE)


def test_every_entry_has_a_label_and_exactly_one_of_record_or_location():
    for entry in PREPARED:
        assert entry["label"].strip() and entry["question"].strip()
        assert ("record_id" in entry) != ("location" in entry), entry["id"]



# Blind pass 2 on #172 (15 Nov).

def test_prepared_entries_load_only_after_the_records_so_a_chosen_record_exists():
    assert "loadPrepared();" not in PAGE.replace("await loadPrepared();", "")
    assert re.search(r"loadRecords\(\)[\s\S]{0,200}\.finally\(loadPrepared\)", PAGE)  # after records, loaded or failed


def test_the_question_box_wraps_so_a_long_question_is_shown_whole():
    assert '<textarea id="question"' in PAGE
    assert 'event.key === "Enter" && !event.shiftKey' in PAGE  # Enter still asks; Shift+Enter is a new line


def test_no_horizontal_scroll_at_phone_width():
    assert re.search(r"form\s*\{[^}]*grid-template-columns:\s*minmax\(0,\s*1fr\)", PAGE)
    assert re.search(r"select,\s*input,\s*textarea\s*\{[^}]*max-width:\s*100%", PAGE)


def test_every_control_has_a_strong_visible_focus():
    assert re.search(r":focus-visible\s*\{[^}]*outline:\s*4px", PAGE)


def test_the_empty_status_line_takes_no_space():
    assert re.search(r"#prepared-status:empty\s*\{[^}]*display:\s*none", PAGE)


# Delta check on #172 (15 Nov).

def test_a_records_failure_still_loads_the_prepared_list():
    assert ".finally(loadPrepared)" in PAGE


def test_enter_that_confirms_an_ime_composition_does_not_ask():
    assert "!event.isComposing" in PAGE


def test_the_explanation_entry_cites_exactly_the_section_it_names(client, monkeypatch):
    # DESIGN 5.27 with 5.29: the section explanation answers from that section only
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    entry = next(p for p in PREPARED if p["id"] == "explain-s67-2")
    body = client.post("/api/answer", json={"question": entry["question"], "record_id": entry["record_id"]}).json()
    assert [c["section_id"] for c in body["citations"]] == ["on-esa-2000:s67.2"]
    assert any(step.get("step") == "explain" for step in body["trace"])
    # pass 1 on #180: the projector shows the prohibition, not a definition, for the prepared wording
    assert body["card"]["citations"][0]["bold"].startswith("No employer shall")
