"""docs/DEMO.md's recording script read as a script: the words to say, in plain paragraphs, with only
"(click)" and "(pause)" as cues, and the same words as the table's "Say" column (17 Nov 2026)."""
import re
from pathlib import Path

DEMO = Path(__file__).resolve().parents[1] / "docs" / "DEMO.md"
CUES = {"(click)", "(pause)"}


def _section(text, heading):
    start = text.index(heading)
    rest = text[start + len(heading):]
    end = re.search(r"^#{2,3} ", rest, flags=re.M)
    return rest[:end.start()] if end else rest


def _spoken_lines():
    body = _section(DEMO.read_text(encoding="utf-8"), "### Spoken script")
    return [l.strip() for l in body.split("\n") if l.strip()]


def _table_say():
    table = _section(DEMO.read_text(encoding="utf-8"), "### Recording script: five beats, under 90 seconds")
    rows = [r for r in table.split("\n") if re.match(r"^\| \d, \d+ s \|", r)]
    return [r.strip().strip("|").split(" | ")[-1].strip() for r in rows]


def test_the_spoken_script_holds_only_words_and_cues():
    lines = _spoken_lines()
    assert lines, "no spoken script"
    for line in lines:
        assert not re.match(r"^(Say|SAY|Beat|Click|CLICK|PAUSE|TIME)\b", line), line
        assert not re.match(r"^[A-Z][A-Za-z\-]*( [A-Za-z\-]+){0,2}: ", line), line
        assert not line.startswith("(") or line in CUES, line
        assert not line.startswith("|"), line


def test_the_spoken_script_says_the_tables_words_in_order_with_one_click_per_beat():
    spoken = [l for l in _spoken_lines() if l not in CUES]
    assert spoken == _table_say()
    assert _spoken_lines() == [x for say in _table_say() for x in ("(click)", say)]   # a click before each beat


def test_the_recording_script_no_longer_quotes_a_premise_count_for_the_deck():
    text = DEMO.read_text(encoding="utf-8")
    script = _section(text, "### Recording script: five beats, under 90 seconds") + _section(text, "### Spoken script")
    assert "0 of 13" not in script   # the deck no longer shows a count; the limits list keeps the measurement
