"""Beat 0 (DESIGN 5.9): an employment-event file read into Facts per worker and employer,
resolved, and counted by outcome with resolve time per record."""
import json
from datetime import date
from pathlib import Path

import pytest

from jurisengine.demo.beat0 import count_outcomes, format_beat0, resolve_all
from jurisengine.demo.events import read_events

AS_OF = date(2026, 11, 12)
HEADER = "event_id,worker_id,employer_id,location_id,location_jurisdiction,kind,federal_work,hired_in,effective_from,effective_to\n"
ROWS = (
    "x1,w-on,e1,l1,CA-ON,hire,false,CA-ON,2025-01-01,\n"
    "x2,w-bc,e1,l2,CA-BC,hire,false,CA-BC,2025-01-01,\n"
    "x3,w-fed,e2,l1,CA-ON,hire,true,CA-ON,2025-01-01,\n"
    "x4,w-unk,e1,l1,CA-ON,hire,,CA-ON,2025-01-01,\n"
    "x5,w-two,e1,l1,CA-ON,hire,false,CA-ON,2025-01-01,\n"
    "x6,w-two,e1,l2,CA-BC,transfer,false,,2025-01-01,\n"
    "x7,w-old,e1,l2,CA-BC,hire,false,CA-BC,2020-01-01,2021-01-01\n"
)


def write(tmp_path: Path, text: str, name: str = "events.csv") -> Path:
    path = tmp_path / name
    path.write_text(text, encoding="utf-8")
    return path


def test_rows_are_grouped_per_worker_and_employer(tmp_path):
    workers = read_events(write(tmp_path, HEADER + ROWS))
    assert sorted(workers) == [("w-bc", "e1"), ("w-fed", "e2"), ("w-old", "e1"), ("w-on", "e1"),
                               ("w-two", "e1"), ("w-unk", "e1")]
    two = workers[("w-two", "e1")].employments
    assert sorted(e.location_jurisdiction for e in two) == ["CA-BC", "CA-ON"]
    assert workers[("w-unk", "e1")].employments[0].federal_work is None
    assert workers[("w-fed", "e2")].employments[0].federal_work is True
    assert workers[("w-old", "e1")].employments[0].effective_to == date(2021, 1, 1)


def test_a_column_map_renames_the_file_headers_to_ours(tmp_path):
    theirs = HEADER.replace("worker_id", "emp_ref").replace("location_jurisdiction", "loc_prov")
    columns = write(tmp_path, json.dumps({"emp_ref": "worker_id", "loc_prov": "location_jurisdiction"}),
                    "columns.json")
    workers = read_events(write(tmp_path, theirs + ROWS), columns)
    assert ("w-on", "e1") in workers


def test_a_missing_column_is_an_input_error_naming_it(tmp_path):
    with pytest.raises(ValueError, match="location_jurisdiction"):
        read_events(write(tmp_path, HEADER.replace("location_jurisdiction", "province") + ROWS))


@pytest.mark.parametrize("value", ["ON", "Ontario", ""])
def test_a_location_jurisdiction_that_is_not_one_of_our_codes_is_an_input_error(tmp_path, value):
    with pytest.raises(ValueError, match="line 2"):
        read_events(write(tmp_path, HEADER + f"x8,w,e,l,{value},hire,false,CA-ON,2025-01-01,\n"))


@pytest.mark.parametrize("row, cell", [
    ("secret-id,w,e,l,Ontario,hire,false,CA-ON,2025-01-01,", "Ontario"),
    ("secret-id,w,e,l,CA-BC,hire,false,British Columbia,2025-01-01,", "British Columbia"),
    ("secret-id,w,e,l,CA-ON,hire,maybe,CA-ON,2025-01-01,", "maybe"),
    ("secret-id,w,e,l,CA-ON,hire,false,CA-ON,2025-13-01,", "2025-13-01"),
    ("secret-id,w,e,l,CA-ON,hire,false,CA-ON,2025-01-01,,hidden-extra", "hidden-extra"),
])
def test_input_errors_name_the_line_and_never_echo_a_cell(tmp_path, row, cell):
    with pytest.raises(ValueError) as caught:
        read_events(write(tmp_path, HEADER + row + "\n"))
    assert "line 2" in str(caught.value)
    assert "secret-id" not in str(caught.value) and cell not in str(caught.value)


def test_a_column_map_onto_a_header_the_file_already_has_is_an_input_error(tmp_path):
    theirs = HEADER.replace("employer_id", "employer_id,emp_ref")
    rows = "".join(line.replace(",e1,", ",e1,w,").replace(",e2,", ",e2,w,") + "\n" for line in ROWS.splitlines())
    columns = write(tmp_path, json.dumps({"emp_ref": "worker_id"}), "columns.json")
    with pytest.raises(ValueError, match="worker_id"):
        read_events(write(tmp_path, theirs + rows), columns)


def test_a_bad_date_is_an_input_error_naming_the_line(tmp_path):
    with pytest.raises(ValueError, match="line 2"):
        read_events(write(tmp_path, HEADER + "x7,w,e,l,CA-ON,hire,false,CA-ON,2025-13-01,\n"))


def test_a_row_with_extra_fields_is_an_input_error(tmp_path):
    with pytest.raises(ValueError, match="line 2"):
        read_events(write(tmp_path, HEADER + "x6,w,e,l,CA-ON,hire,false,CA-ON,2025-01-01,,extra\n"))


@pytest.mark.parametrize("value", ["BC", "British Columbia"])
def test_a_hired_in_that_is_not_one_of_our_codes_is_an_input_error(tmp_path, value):
    with pytest.raises(ValueError, match="line 2"):
        read_events(write(tmp_path, HEADER + f"x5,w,e,l,CA-BC,hire,false,{value},2025-01-01,\n"))


def test_files_with_a_byte_order_mark_are_read(tmp_path):
    theirs = HEADER.replace("worker_id", "emp_ref")
    events = tmp_path / "bom.csv"
    events.write_text(theirs + ROWS, encoding="utf-8-sig")
    columns = tmp_path / "bom.json"
    columns.write_text(json.dumps({"emp_ref": "worker_id"}), encoding="utf-8-sig")
    assert ("w-on", "e1") in read_events(events, columns)


@pytest.mark.parametrize("mapping", [{"a": "worker_id", "b": "worker_id"}, {"a": "not_our_column"}])
def test_a_column_map_with_a_duplicate_or_unknown_target_is_an_input_error(tmp_path, mapping):
    with pytest.raises(ValueError, match="columns"):
        read_events(write(tmp_path, HEADER + ROWS), write(tmp_path, json.dumps(mapping), "columns.json"))


def test_a_column_map_that_is_not_an_object_is_an_input_error(tmp_path):
    columns = write(tmp_path, "[1, 2]", "columns.json")
    with pytest.raises(ValueError, match="columns"):
        read_events(write(tmp_path, HEADER + ROWS), columns)


def test_a_bad_federal_flag_is_an_input_error_naming_the_line(tmp_path):
    with pytest.raises(ValueError, match="line 2"):
        read_events(write(tmp_path, HEADER + "x9,w,e,l,CA-ON,hire,maybe,CA-ON,2025-01-01,\n"))


def test_outcomes_are_counted_by_resolved_jurisdiction_and_coverage(tmp_path):
    results = resolve_all(read_events(write(tmp_path, HEADER + ROWS)), AS_OF)
    counts = count_outcomes(results, covered={"CA-ON", "CA"})
    assert counts == {("CA-ON", "answerable"): 1, ("CA-BC", "NOT_COVERED"): 1, ("CA", "answerable"): 1,
                      ("JURISDICTION_UNRESOLVED", ""): 3}
    assert len(results) == 6 and all(r.micros >= 0 for r in results)


def test_the_printout_has_counts_per_outcome_and_resolve_time_per_record(tmp_path):
    results = resolve_all(read_events(write(tmp_path, HEADER + ROWS)), AS_OF)
    lines = format_beat0(results, covered={"CA-ON", "CA"}, events=7, as_of=AS_OF).splitlines()
    assert lines[0] == "=== beat 0: jurisdiction resolution over 7 employment events, 6 records, as of 2026-11-12"
    assert "  CA-ON: 1 (answerable)" in lines
    assert "  CA-BC: 1 (NOT_COVERED: no statute text loaded)" in lines
    assert "  CA (federal): 1 (answerable)" in lines
    assert "  JURISDICTION_UNRESOLVED: 3" in lines
    at = lines.index("  JURISDICTION_UNRESOLVED: 3")
    # why each is unresolved: the clarifying fact the resolver asks for (aggregates only, 5.3)
    # w-two works in ON and BC: each statute is a candidate, so it asks for both facts
    assert lines[at + 1:at + 5] == ["    asks for bc_connection: 1", "    asks for federal_work: 1",
                                    "    asks for on_home_base: 1", "    asks for work_location: 1"]
    timing = [line for line in lines if line.startswith("  resolve time per record:")]
    assert len(timing) == 1 and "mean=" in timing[0] and "p95=" in timing[0] and "max=" in timing[0]
    assert "us" in timing[0] and "total=" in timing[0]


def test_unresolved_records_no_fact_can_settle_are_counted_last():
    from jurisengine.demo.beat0 import Resolved, unresolved_causes
    results = [Resolved(None, 1.0, ()), Resolved(None, 1.0, ("federal_work",)), Resolved("CA-ON", 1.0)]
    assert unresolved_causes(results) == ["    asks for federal_work: 1", "    no single fact settles it: 1"]


def test_the_synthetic_file_in_the_repository_reads_and_resolves():
    path = Path(__file__).resolve().parents[2] / "data" / "demo" / "synthetic_events.csv"
    workers = read_events(path)
    results = resolve_all(workers, AS_OF)
    assert len(results) == len(workers) >= 1000
    resolved = {r.jurisdiction for r in results if r.jurisdiction}
    assert {"CA-ON", "CA-BC", "CA"} <= resolved
    assert any(r.jurisdiction is None for r in results)
