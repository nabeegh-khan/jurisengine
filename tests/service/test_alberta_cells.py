"""The four Alberta cells added with the concept table (DESIGN 5.18 rule 4, test 5): read from the
loaded Code (docs/SEED.md), checked by check_cells and pinned as the other cells are."""
import csv
from datetime import date
from pathlib import Path

import pytest

from jurisengine.checks.cells import check_cells
from jurisengine.service.locale import load_locale
from jurisengine.service.memory_ports import MemoryPorts
from jurisengine.service.pipeline import Request, answer
from jurisengine.snapshot import build_snapshot

ROOT = Path(__file__).resolve().parents[2]
AS_OF = date(2026, 11, 12)
ALBERTA = ("p-abw", "e-abw")
CELLS = {  # topic -> (status, sections), as recorded in docs/SEED.md
    "public_holidays": ("confirmed", ["ab-esc-2000:s25", "ab-esc-2000:s26(1)"]),
    "vacation": ("confirmed", ["ab-esc-2000:s34(1)", "ab-esc-2000:s34.1", "ab-esc-2000:s34.2"]),
    "termination_notice": ("confirmed", ["ab-esc-2000:s56", "ab-esc-2000:s57(1)"]),
    "severance_pay": ("not_applicable", []),
}
QUESTIONS = {
    "public_holidays": "Am I paid for a general holiday?",
    "vacation": "How many weeks of vacation do I get?",
    "termination_notice": "How much notice must my employer give me if I am terminated?",
    "severance_pay": "I was let go after 8 years. How much severance am I entitled to?",
}


def read(name):
    with (ROOT / "data" / "seed" / f"{name}.csv").open(encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


@pytest.fixture(scope="module")
def ports():
    return MemoryPorts.from_files(sorted((ROOT / "data" / "corpus").glob("*.txt")), ROOT / "data" / "seed", "en")


@pytest.mark.parametrize("topic", sorted(CELLS))
def test_the_alberta_cell_has_its_status_and_sections(topic):
    status, sections = CELLS[topic]
    assert [r["status"] for r in read("topic_cell") if (r["topic"], r["jurisdiction"]) == (topic, "CA-AB")] == [status]
    assert sorted(r["section_id"] for r in read("topic_cell_section")
                  if (r["topic"], r["jurisdiction"]) == (topic, "CA-AB")) == sections


def test_check_cells_passes_on_the_seed():
    assert check_cells(build_snapshot(ROOT / "data" / "corpus", ROOT / "data" / "seed"), AS_OF) == []


@pytest.mark.parametrize("topic", ["public_holidays", "vacation", "termination_notice"])
def test_an_alberta_question_is_answered_with_the_cell_pinned_first(ports, topic):
    out = answer(Request(QUESTIONS[topic], *ALBERTA, None, AS_OF), ports, load_locale("en"))
    pinned = CELLS[topic][1]
    assert (out.status, out.jurisdiction) == ("answer", "CA-AB")
    retrieve = next(s for s in out.trace if s["step"] == "retrieve")
    assert retrieve["pinned"] == pinned
    assert [c["section_id"] for c in out.citations][:len(pinned)] == pinned


def test_alberta_severance_is_answered_from_the_termination_cell_with_the_absent_line(ports):
    out = answer(Request(QUESTIONS["severance_pay"], *ALBERTA, None, AS_OF), ports, load_locale("en"))
    topic = next(s for s in out.trace if s["step"] == "topic")
    assert (out.status, out.jurisdiction) == ("answer", "CA-AB")
    assert (topic["topic"], topic["cell_status"], topic["fallback"]) == ("severance_pay", "not_applicable",
                                                                           "termination_notice")
    assert out.text.startswith(load_locale("en")["absent.severance_pay.CA-AB"])
    assert next(s for s in out.trace if s["step"] == "retrieve")["pinned"] == CELLS["termination_notice"][1]
