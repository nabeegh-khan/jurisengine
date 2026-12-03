"""DESIGN 5.21 tests 10 (the trace holds no personal data) and 11 (the citation chain)."""
import hashlib
import json
import re

import pytest
from shift_helpers import (
    DATA,
    MOVES_TO_ALBERTA,
    PRIYA,
    ROLE_CHANGE,
    SECTIONS,
    month,
    rows,
    write_dataset,
)

from jurisengine.shifts.run import run

PRIVATE_FIELDS = {"name", "first_name", "last_name", "email", "phone", "address", "birth_date", "sin"}
CASES = [PRIYA, ROLE_CHANGE, MOVES_TO_ALBERTA]  # tests 5 to 7


def _keys(node):
    if isinstance(node, dict):
        for key, value in node.items():
            yield key
            yield from _keys(value)
    elif isinstance(node, list):
        for value in node:
            yield from _keys(value)


def leaks(trace) -> list[str]:
    """Private field names used as keys, and private values found anywhere in the serialised trace."""
    found = sorted(PRIVATE_FIELDS & set(_keys(trace)))
    text = json.dumps(trace, ensure_ascii=False)
    for person in rows("person_private.csv"):
        found += [v for k, v in person.items() if k != "employee_key" and v and v in text]
    return found


@pytest.mark.parametrize("key", CASES)
def test_10_the_trace_holds_no_private_field(key, ports):
    trace = run(DATA, month(key, claimed=14), ports)["trace"]
    assert trace["employee_key"] == key
    assert leaks(trace) == []


def test_10_the_check_would_catch_a_copied_private_field(ports):
    trace = run(DATA, month(PRIYA, claimed=14), ports)["trace"]
    [priya] = [p for p in rows("person_private.csv") if p["employee_key"] == PRIYA]
    trace["segments"][0]["name"] = priya["name"]
    assert leaks(trace) == ["name", priya["name"]]


def test_10_only_the_engine_reads_dataset_files_not_person_private():
    source = "".join(p.read_text(encoding="utf-8") for p in (DATA.parents[1] / "src" / "jurisengine" / "shifts").glob("*.py"))
    assert "person_private" not in source


def _header_hash(instrument: str) -> str:
    text = (SECTIONS / f"{instrument}.txt").read_text(encoding="utf-8")
    return re.search(r"^# SHA-256 ([0-9a-f]{64})", text, re.MULTILINE).group(1)


@pytest.mark.parametrize("key", CASES)
def test_11_each_period_line_carries_its_chain(key, ports):
    result = run(DATA, month(key, claimed=14), ports)
    lines = [law for s in result["segments"] for p in s["result"]["periods"] for law in p["law"]]
    assert lines
    for law in lines:
        assert law["chunk_id"] == "chunk:" + hashlib.sha256(law["quote"].encode("utf-8")).hexdigest()[:16]
        assert law["file_sha256"] == _header_hash(law["section_id"].split(":")[0])


def test_11_each_day_line_carries_its_chain(ports):
    result = run(DATA, month(PRIYA, claimed=14), ports)
    for day in result["segments"][0]["days"]:
        assert day["chunk_id"] == "chunk:" + hashlib.sha256(day["quote"].encode("utf-8")).hexdigest()[:16]
        assert day["file_sha256"] == _header_hash("on-esa-2000")


def test_11_the_trace_names_rules_and_rows(ports):
    trace = run(DATA, month(PRIYA, claimed=14), ports)["trace"]
    [segment] = trace["segments"]
    assert segment["attribute_rows"]["role"]
    period = segment["periods"][0]
    assert {"section_id", "chunk_id", "file_sha256"} <= set(period["rules"][0])


# DESIGN 5.21, After verifier pass 1: private values planted in Dataset D free text and invalid cells
PLANTED_KEY = "emp-0e0e0e01"


def _planted() -> dict:
    [priya, omar, lena] = rows("person_private.csv")
    return {"by": priya["email"], "role": omar["name"], "cell": lena["name"], "start": priya["name"]}


def _ontario_rows(role: str, by: str, federal: str = "false") -> list[list[str]]:
    review = json.dumps({"instrument": "O. Reg. 285/01", "result": "not_exempt", "by": by})
    return [["a-1", PLANTED_KEY, "location_id", "l-tor", "2026-01-01", "", ""],
            ["a-2", PLANTED_KEY, "federal_work", federal, "2026-01-01", "", ""],
            ["a-3", PLANTED_KEY, "role", role, "2026-01-01", "", ""],
            ["a-4", PLANTED_KEY, "work_week_start", "sunday", "2026-01-01", "", ""],
            ["a-5", PLANTED_KEY, "exemption_review", review, "2026-01-01", "", ""]]


def _week():
    return {"employee_key": PLANTED_KEY, "range": {"from": "2026-10-04", "to": "2026-10-10"},
            "general_holidays": [], "claimed_overtime_hours": None, "policy": None}


def test_10_free_text_values_reach_neither_trace_nor_output(tmp_path, ports):
    planted = _planted()
    shift = ["s-1", PLANTED_KEY, "2026-10-05T09:00:00-04:00", "2026-10-05T17:00:00-04:00", ""]
    folder = write_dataset(tmp_path, [shift], _ontario_rows(planted["role"], planted["by"]))
    result = run(folder, _week(), ports)
    assert result["status"] == "COMPUTED"
    shown = json.dumps(result, ensure_ascii=False, default=str)
    assert planted["role"] not in shown and planted["by"] not in shown
    assert "a-5" in result["segments"][0]["result"]["exemption"]["line"]  # the review's row, not `by`


def test_10_invalid_cells_are_named_by_file_row_and_column_not_value(tmp_path, ports):
    planted = _planted()
    shift = ["s-1", PLANTED_KEY, planted["start"], "2026-10-05T17:00:00-04:00", ""]
    folder = write_dataset(tmp_path, [shift], _ontario_rows("analyst", "payroll", federal=planted["cell"]))
    result = run(folder, _week(), ports)
    assert result["status"] == "REFUSED"
    shown = json.dumps(result, ensure_ascii=False, default=str)
    assert planted["cell"] not in shown and planted["start"] not in shown
    assert "shift.csv row s-1, column start" in result["message"]
    assert "attribute.csv row a-2, column value" in result["message"]
