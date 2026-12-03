"""PASS/FAIL report for the integrity checks (DESIGN section 4)."""
from datetime import date

from jurisengine.checks.report import run_checks

AS_OF = date(2026, 11, 12)


def test_empty_snapshot_passes_every_check():
    lines, ok = run_checks({}, {"en": {}}, AS_OF)
    assert ok
    assert lines == ["PASS check_cells", "PASS check_questions", "PASS check_events",
                     "PASS check_locales", "PASS check_licences"]


def test_a_failing_check_prints_its_problems_and_fails_the_run():
    snap = {"topic_cell": [{"topic": "overtime", "jurisdiction": "CA-ON", "status": "confirmed"}],
            "instrument": [{"id": "on-act", "jurisdiction": "CA-ON", "ingest_status": "ingested",
                            "licence": "x", "source_url": "x", "read_date": AS_OF,
                            "scope_citation": "x", "scope_url": "x"}]}
    lines, ok = run_checks(snap, {"en": {"topic.overtime": "overtime"}}, AS_OF)  # 5.16 name
    assert not ok
    assert lines[0] == "FAIL check_cells: 1 problem"
    assert lines[1] == "  overtime/CA-ON: confirmed cell has no section"
    assert lines[2:] == ["PASS check_questions", "PASS check_events",
                         "PASS check_locales", "PASS check_licences"]
