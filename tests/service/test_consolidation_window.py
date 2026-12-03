"""Review B4 (#38), DESIGN 5.8: an as-of date outside [consolidation start, read date] of the
jurisdiction's ingested text is refused with OUTSIDE_CONSOLIDATION, before retrieval."""
from datetime import date
from pathlib import Path

import pytest

from jurisengine.service.cli import main
from jurisengine.service.locale import load_locale
from jurisengine.service.pipeline import Instrument, Request, answer
from test_pipeline import FakePorts

ROOT = Path(__file__).resolve().parents[2]
CORPUS, SEED = str(ROOT / "data" / "corpus"), str(ROOT / "data" / "seed")
QUESTION = "After how many hours in a work week does overtime pay start?"


class WindowPorts(FakePorts):
    def instruments(self, jurisdiction):
        return [Instrument("on-esa-2000", "ingested", "work_location", "ESA 2000, s. 3(1)", "https://on",
                           "CA-ON", date(2026, 1, 1), date(2026, 11, 12))]


@pytest.mark.parametrize("as_of", [date(2025, 12, 31), date(2026, 11, 13)])
def test_a_date_outside_the_window_is_refused_before_retrieval(as_of):
    out = answer(Request(QUESTION, None, None, "CA-ON", as_of), WindowPorts(), load_locale("en"))
    assert (out.status, out.reason_code) == ("refusal", "OUTSIDE_CONSOLIDATION")
    assert "retrieve" not in [s["step"] for s in out.trace]
    window = [s for s in out.trace if s["step"] == "window"][0]
    assert (window["from"], window["to"]) == ("2026-01-01", "2026-11-12")


@pytest.mark.parametrize("as_of", [date(2026, 1, 1), date(2026, 11, 12)])
def test_the_window_includes_both_ends(as_of):
    out = answer(Request(QUESTION, None, None, "CA-ON", as_of), WindowPorts(), load_locale("en"))
    assert out.reason_code != "OUTSIDE_CONSOLIDATION"


@pytest.mark.parametrize("as_of", ["2026-10-30", "2030-06-01"])
def test_the_reviews_bc_dates_are_outside_the_window(capsys, as_of):
    assert main(["ask", "--fixtures", CORPUS, "--seed", SEED, "--jurisdiction", "CA-BC", "--as-of", as_of,
                 QUESTION]) == 0
    assert capsys.readouterr().out.splitlines()[0] == \
        "status: refusal  jurisdiction: CA-BC  reason: OUTSIDE_CONSOLIDATION"


def test_the_default_as_of_is_the_run_date(monkeypatch, capsys):
    import jurisengine.service.cli as cli

    class Today(date):
        @classmethod
        def today(cls):
            return date(2026, 11, 5)  # inside the BC window, and not the old fixed default
    monkeypatch.setattr(cli, "date", Today)
    assert main(["ask", "--fixtures", CORPUS, "--seed", SEED, "--jurisdiction", "CA-BC", QUESTION]) == 0
    assert "in force on 2026-11-05" in capsys.readouterr().out


def test_memory_adapter_reports_each_instruments_window():
    from jurisengine.service.memory_ports import MemoryPorts

    ports = MemoryPorts.from_files(sorted((ROOT / "data" / "corpus").glob("*.txt")), Path(SEED), "en")
    bc = ports.instruments("CA-BC")[0]
    assert (bc.window_from, bc.window_to) == (date(2026, 11, 3), date(2026, 11, 12))
    assert ports.instruments("CA-QC")[0].window_from is None  # not ingested: no window
