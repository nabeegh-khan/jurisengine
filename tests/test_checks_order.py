"""Problem lines are printed sorted, whatever the row order (DESIGN 4, #25)."""
from datetime import date

from jurisengine.checks.report import run_checks


def test_problem_lines_are_sorted_within_a_check():
    snapshot = {"topic_cell": [
        {"topic": "zz_last", "jurisdiction": "CA-ON", "status": "confirmed"},
        {"topic": "aa_first", "jurisdiction": "CA-ON", "status": "confirmed"},
    ]}
    lines, ok = run_checks(snapshot, {"en": {}}, date(2026, 11, 12))
    assert not ok
    assert lines[:3] == ["FAIL check_cells: 2 problems",
                         "  aa_first/CA-ON: confirmed cell has no section",
                         "  zz_last/CA-ON: confirmed cell has no section"]
