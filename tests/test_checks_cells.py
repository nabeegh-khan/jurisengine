"""check_cells and check_licences (DESIGN section 4, checks 1 and 5)."""
from datetime import date

from jurisengine.checks import check_cells, check_licences

AS_OF = date(2026, 11, 12)


def snapshot(**tables):
    base = {
        "instrument": [
            {"id": "on-act", "jurisdiction": "CA-ON", "ingest_status": "ingested",
             "licence": "open", "source_url": "https://example.org/on",
             "read_date": date(2026, 11, 12), "scope_citation": "ON, s. 3(1)",
             "scope_url": "https://example.org/on#s3"},
            {"id": "qc-act", "jurisdiction": "CA-QC", "ingest_status": "not_licensed",
             "licence": "authorisation required", "source_url": "https://example.org/qc",
             "read_date": date(2026, 11, 12), "scope_citation": "QC, s. 2",
             "scope_url": "https://example.org/qc#s2"},
        ],
        "section": [
            {"id": "on-act:s1", "instrument_id": "on-act", "jurisdiction": "CA-ON",
             "in_force_from": date(2020, 1, 1), "in_force_to": None},
            {"id": "on-act:s2", "instrument_id": "on-act", "jurisdiction": "CA-ON",
             "in_force_from": date(2020, 1, 1), "in_force_to": date(2025, 1, 1)},
        ],
        "topic_cell": [],
        "topic_cell_section": [],
    }
    base.update(tables)
    return base


def cell(topic, jur, status):
    return {"topic": topic, "jurisdiction": jur, "status": status}


def link(topic, jur, sid):
    return {"topic": topic, "jurisdiction": jur, "section_id": sid}


def test_clean_cells_pass():
    snap = snapshot(topic_cell=[cell("overtime", "CA-ON", "confirmed"),
                                cell("tips", "CA-ON", "not_applicable")],
                    topic_cell_section=[link("overtime", "CA-ON", "on-act:s1")])
    assert check_cells(snap, AS_OF) == []


def test_missing_section_is_a_problem():
    snap = snapshot(topic_cell=[cell("overtime", "CA-ON", "confirmed")],
                    topic_cell_section=[link("overtime", "CA-ON", "on-act:s9")])
    assert check_cells(snap, AS_OF) == ["overtime/CA-ON: section on-act:s9 does not exist"]


def test_section_from_another_jurisdiction_is_a_problem():
    snap = snapshot(topic_cell=[cell("overtime", "CA-BC", "confirmed")],
                    topic_cell_section=[link("overtime", "CA-BC", "on-act:s1")])
    assert check_cells(snap, AS_OF) == [
        "overtime/CA-BC: section on-act:s1 belongs to CA-ON"]


def test_section_not_in_force_is_a_problem():
    snap = snapshot(topic_cell=[cell("overtime", "CA-ON", "confirmed")],
                    topic_cell_section=[link("overtime", "CA-ON", "on-act:s2")])
    assert check_cells(snap, AS_OF) == [
        "overtime/CA-ON: section on-act:s2 is not in force on 2026-11-12"]


def test_not_applicable_cell_with_sections_is_a_problem():
    snap = snapshot(topic_cell=[cell("tips", "CA-ON", "not_applicable")],
                    topic_cell_section=[link("tips", "CA-ON", "on-act:s1")])
    assert check_cells(snap, AS_OF) == ["tips/CA-ON: not_applicable cell has 1 section(s)"]


def test_confirmed_cell_without_sections_is_a_problem():
    snap = snapshot(topic_cell=[cell("overtime", "CA-ON", "confirmed")])
    assert check_cells(snap, AS_OF) == ["overtime/CA-ON: confirmed cell has no section"]


def test_licences_clean_snapshot_passes():
    assert check_licences(snapshot()) == []


def test_section_under_a_non_ingested_instrument_is_a_problem():
    qc = {"id": "qc-act:s2", "instrument_id": "qc-act", "jurisdiction": "CA-QC",
          "in_force_from": date(2020, 1, 1), "in_force_to": None}
    snap = snapshot()
    snap["section"] = snap["section"] + [qc]
    assert check_licences(snap) == ["section qc-act:s2: instrument qc-act is not_licensed"]


def test_topic_cell_in_a_jurisdiction_with_nothing_ingested_is_a_problem():
    snap = snapshot(topic_cell=[cell("overtime", "CA-QC", "needs_read")])
    assert check_licences(snap) == [
        "topic cell overtime/CA-QC: no instrument of CA-QC is ingested"]


def test_instrument_missing_provenance_is_a_problem():
    snap = snapshot()
    snap["instrument"][0]["scope_url"] = ""
    snap["instrument"][1]["licence"] = None
    assert check_licences(snap) == [
        "instrument on-act: missing scope_url",
        "instrument qc-act: missing licence",
    ]
