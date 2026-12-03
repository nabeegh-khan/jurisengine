"""DESIGN 5.17 (#95): invisible format characters (Unicode category Cf) do not change what a
question matches. Matching sees the question without them; the request keeps the typed text."""
from dataclasses import asdict
from datetime import date
from pathlib import Path

import pytest

from jurisengine.service.locale import load_locale
from jurisengine.service.memory_ports import MemoryPorts
from jurisengine.service.pipeline import Request, answer
from jurisengine.service.retrieval import fold

ROOT = Path(__file__).resolve().parents[2]
AS_OF = date(2026, 11, 12)
FORMAT_CHARACTERS = ["​", "‌", "‍", "⁠", "﻿", "­"]
ONTARIO = "I work 46 hours a week. After how many hours in the week is overtime pay owed?"
FRENCH = "J'ai travaillé 46 heures cette semaine. Ai-je droit à des heures supplémentaires ?"
ROLE = "I am a supervisor in Ontario. Am I owed overtime after 44 hours?"


@pytest.fixture(scope="module")
def ports():
    return MemoryPorts.from_files(sorted((ROOT / "data" / "corpus").glob("*.txt")), ROOT / "data" / "seed", "en")


def outcome(ports, question, person="p-ana", employer="e-on"):
    """Everything the asker sees and the trace records, without timings (they vary per run)."""
    result = asdict(answer(Request(question, person, employer, None, AS_OF), ports, load_locale("en")))
    result.pop("timings")
    return result


def inside(text, word, char):
    """`text` with `char` placed in the middle of its first `word`."""
    at = text.index(word) + len(word) // 2
    return text[:at] + char + text[at:]


@pytest.mark.parametrize("char", FORMAT_CHARACTERS, ids=lambda c: f"U+{ord(c):04X}")
def test_a_format_character_inside_overtime_changes_nothing(ports, char):
    clean = outcome(ports, ONTARIO)
    assert clean["status"] == "answer"
    assert outcome(ports, inside(ONTARIO, "overtime", char)) == clean


@pytest.mark.parametrize("char", FORMAT_CHARACTERS, ids=lambda c: f"U+{ord(c):04X}")
def test_a_format_character_inside_a_french_term_changes_nothing(ports, char):
    clean = outcome(ports, FRENCH, "p-chen", "e-bank")
    assert clean["status"] == "answer"
    assert outcome(ports, inside(FRENCH, "supplémentaires", char), "p-chen", "e-bank") == clean


@pytest.mark.parametrize("char", FORMAT_CHARACTERS, ids=lambda c: f"U+{ord(c):04X}")
def test_a_format_character_inside_a_stated_role_changes_nothing(ports, char):
    clean = outcome(ports, ROLE, "p-gus", "e-on")
    assert clean["reason_code"] == "NOT_APPLICABLE"
    assert outcome(ports, inside(ROLE, "supervisor", char), "p-gus", "e-on") == clean


def test_text_without_format_characters_folds_as_before():
    text = "Ai-je droit à des heures supplémentaires ? It’s 44 HOURS."
    assert fold(text) == "ai-je droit a des heures supplementaires ? it's 44 hours."
    assert fold("over​time") == fold("overtime")


def test_a_question_of_format_characters_only_is_refused_as_an_empty_one(ports):
    assert outcome(ports, "​⁠﻿") == outcome(ports, "")
