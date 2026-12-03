"""The ablation's filter-off adapter keeps the adapter contract (DESIGN 6.2, 5.13): built from a
memory adapter, it has the same term pairs, so a French-worded question takes the term path."""
from datetime import date
from pathlib import Path

from jurisengine.harness.ablation import FilterOffPorts
from jurisengine.service.locale import load_locale
from jurisengine.service.memory_ports import MemoryPorts
from jurisengine.service.pipeline import Request, answer

ROOT = Path(__file__).resolve().parents[1]


def test_the_filter_off_adapter_has_the_memory_adapters_pairs_and_routes_a_french_question():
    ports = MemoryPorts.from_files(sorted((ROOT / "data" / "corpus").glob("*.txt")), ROOT / "data" / "seed", "en")
    off = FilterOffPorts.wrap(ports)
    assert off.term_pairs() == ports.term_pairs() and len(off.term_pairs()) == 3
    request = Request("Ai-je droit à des heures supplémentaires ?", None, None, "CA", date(2026, 11, 12))
    out = answer(request, off, load_locale("en"))
    topic = next(s for s in out.trace if s["step"] == "topic")
    assert (topic["topic"], [t["id"] for t in topic["terms"]]) == ("overtime_weekly", ["ca-overtime"])


def test_the_filter_off_adapter_has_the_concept_rows_and_refuses_as_the_full_adapter_does():  # DESIGN 5.18
    ports = MemoryPorts.from_files(sorted((ROOT / "data" / "corpus").glob("*.txt")), ROOT / "data" / "seed", "en")
    off = FilterOffPorts.wrap(ports)
    assert off.concept_scope("whmis", "CA-ON") == ports.concept_scope("whmis", "CA-ON") != []
    request = Request("Do I need WHMIS training?", None, None, "CA-ON", date(2026, 11, 12))
    assert answer(request, off, load_locale("en")).reason_code == "NOT_COVERED"
