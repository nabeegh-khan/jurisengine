"""DESIGN 5.14, test 6 (first half): the four averaging cells pass check_cells (DESIGN 4, check 1)."""
from datetime import date
from pathlib import Path

from jurisengine.checks.cells import check_cells
from jurisengine.snapshot import build_snapshot

ROOT = Path(__file__).resolve().parents[1]
CELLS = {  # DESIGN 5.14 table
    "CA-ON": ["on-esa-2000:s22(1)", "on-esa-2000:s22(2)"],
    "CA-BC": ["bc-esa-1996:s37(1)", "bc-esa-1996:s37(5)", "bc-esa-1996:s37(6)"],
    "CA": ["ca-clc-1985:s169(1)", "ca-clc-1985:s169(2)", "ca-clc-1985:s174(1)"],
    "CA-AB": ["ab-esc-2000:s23.1(1)"],
}


def test_the_four_averaging_cells_are_confirmed_with_the_designed_sections_and_pass_check_cells():
    snapshot = build_snapshot(ROOT / "data" / "corpus", ROOT / "data" / "seed")
    cells = {c["jurisdiction"]: c["status"] for c in snapshot["topic_cell"] if c["topic"] == "overtime_averaging"}
    assert cells == {j: "confirmed" for j in CELLS}
    links = {}
    for link in snapshot["topic_cell_section"]:
        if link["topic"] == "overtime_averaging":
            links.setdefault(link["jurisdiction"], []).append(link["section_id"])
    assert {j: sorted(ids) for j, ids in links.items()} == CELLS
    assert check_cells(snapshot, date(2026, 11, 12)) == []
