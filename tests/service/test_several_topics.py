"""DESIGN 5.16 (#93): a question that touches two or more topics is refused NO_SUPPORT with a
text that names the topics and asks for one question at a time."""
from datetime import date
from pathlib import Path

import pytest

from jurisengine.checks.locales import check_locales
from jurisengine.reference import REASON_CODES
from jurisengine.service.locale import load_locale
from jurisengine.service.memory_ports import MemoryPorts
from jurisengine.service.pipeline import Request, answer

ROOT = Path(__file__).resolve().parents[2]
AS_OF = date(2026, 11, 12)


@pytest.fixture(scope="module")
def ports():
    return MemoryPorts.from_files(sorted((ROOT / "data" / "corpus").glob("*.txt")), ROOT / "data" / "seed", "en")


def ask(ports, question, person="p-ana", employer="e-on"):
    return answer(Request(question, person, employer, None, AS_OF), ports, load_locale("en"))


def topic_step(outcome):
    return next(s for s in outcome.trace if s["step"] == "topic")


# 1. Two topics in one English question.
def test_overtime_and_vacation_in_one_question_names_both_and_asks_one_at_a_time(ports):
    out = ask(ports, "How much overtime and how much vacation am I owed?")
    assert (out.status, out.reason_code) == ("refusal", "NO_SUPPORT")
    locale = load_locale("en")
    assert locale["topic.overtime_weekly"] in out.text and locale["topic.vacation"] in out.text
    assert "one question at a time" in out.text
    assert topic_step(out)["matched"] == ["overtime_weekly", "vacation"]


# 2. A French term and an English topic for a federal worker.
def test_a_french_term_and_an_english_topic_get_the_same_text(ports):
    out = ask(ports, "J'ai fait des heures supplémentaires. How much vacation do I get?", "p-chen", "e-bank")
    assert (out.status, out.reason_code) == ("refusal", "NO_SUPPORT")
    assert "one question at a time" in out.text
    assert len(topic_step(out)["matched"]) >= 2


# 3. A question in no topic keeps the general text and trace.
def test_a_question_in_no_topic_keeps_the_general_refusal(ports):
    out = ask(ports, "What is the capital of Ontario?")
    assert out.text == load_locale("en")["reason.NO_SUPPORT"]
    assert "matched" not in topic_step(out)


# 4. Daily overtime refines weekly: one topic, answered.
def test_daily_overtime_is_one_topic_and_is_answered(ports):
    out = ask(ports, "I worked 10 hours a day. Is daily overtime owed?", "p-ben", "e-bc")
    assert out.status == "answer"
    assert "matched" not in topic_step(out)


# 5. check_locales requires a name for every topic with a cell.
def test_check_locales_requires_a_name_for_every_topic_with_a_cell():
    snapshot = {"reason_code": [{"code": c} for c in REASON_CODES if c != "JURISDICTION_UNRESOLVED"],
                "topic_cell": [{"topic": "vacation", "jurisdiction": "CA-ON", "status": "confirmed"}]}
    strings = {f"reason.{c}": "x" for c in REASON_CODES if c != "JURISDICTION_UNRESOLVED"}
    strings["several_topics"] = "{topics}"
    assert check_locales(snapshot, {"en": strings}) == ["locale en: missing topic.vacation"]
    assert check_locales(snapshot, {"en": strings | {"topic.vacation": "vacation"}}) == []


def test_every_locale_file_has_each_key_once():
    """Two branches that each add the same key merge without a conflict and leave a duplicate,
    which json keeps silently (the last wins); found merging #116 into #93, 13 Nov 2026."""
    import json
    for path in sorted((ROOT / "locales").glob("*.json")):
        pairs = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=lambda p: p)
        keys = [k for k, _ in pairs]
        assert sorted({k for k in keys if keys.count(k) > 1}) == [], path.name


def test_refinement_applies_across_english_and_term_pair_topics(ports):
    """Verifier of #112: daily refines weekly (5.5) also when one half is a French term, so the
    question is one topic and does not get the several-topics text."""
    out = ask(ports, "J'ai fait des heures supplémentaires. Is daily overtime owed after 8 hours?",
              "p-chen", "e-bank")
    assert "one question at a time" not in out.text
    assert "matched" not in topic_step(out)


def test_the_one_at_a_time_text_only_when_each_topic_can_be_answered_or_named_here(ports):
    """Verifier of #112: a BC worker asking about two concepts with no cell and no concept row in
    BC would be refused for each half asked alone, so the text must not promise otherwise."""
    out = ask(ports, "Do I need WHMIS training and what does my employer do about workplace harassment?",
              "p-ben", "e-bc")
    assert out.reason_code == "NO_SUPPORT"
    assert out.text == load_locale("en")["reason.NO_SUPPORT"]
    assert topic_step(out)["matched"] == ["whmis", "workplace_harassment"]
