"""S1, DESIGN 6.3: CI replays the two committed stub batches on the in-memory adapter and the
counts must equal the table in docs/EVAL.md ("Simulation runs"), so the table cannot drift."""
from datetime import date
from pathlib import Path

import pytest

from jurisengine.sim.runner import run_batch

ROOT = Path(__file__).resolve().parents[1]
CORPUS = sorted((ROOT / "data" / "corpus").glob("*.txt"))
SEED = ROOT / "data" / "seed"
AS_OF = date(2026, 11, 12)

# Every number here is a row of the EVAL.md table; change both together.
EXPECTED = {
    "eval-stub.jsonl": (None, {
        "cases": 360, "citations": 432, "citations_resolving": 432, "contaminating_citations": 0,
        "stable": 360, "derivable": 160, "outcome_matches": 150, "reason_matches": 151,
        "answered": 98, "refused_correctly": 52, "refused_wrongly": 9, "answered_wrongly": 1,
        "other_place": 40, "other_place_records": 9, "other_place_records_same": 5,
        "other_place_records_unresolved": 4, "other_place_records_moved": 0}),
    "probes-stub.jsonl": (ROOT / "data" / "probes", {
        "cases": 288, "citations": 273, "citations_resolving": 273, "contaminating_citations": 0,
        "stable": 288, "derivable": 128, "outcome_matches": 114, "reason_matches": 114,
        "answered": 58, "refused_correctly": 56, "refused_wrongly": 11, "answered_wrongly": 3,
        "other_place": 32, "other_place_records": 32, "other_place_records_same": 25,
        "other_place_records_unresolved": 7, "other_place_records_moved": 0}),
}


@pytest.mark.parametrize("name", sorted(EXPECTED))
def test_the_committed_batch_replays_to_the_eval_table(name):
    questions, expected = EXPECTED[name]
    counts = run_batch(ROOT / "data" / "sim" / name, CORPUS, SEED, AS_OF, questions)
    assert counts == expected
