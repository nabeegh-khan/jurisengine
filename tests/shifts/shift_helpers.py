"""Paths, requests and readers shared by the DESIGN 5.21 tests (imported by name, unlike conftest).

Every figure a test asserts is copied from DESIGN 5.21 (or 5.20 test 1 for the Ontario month),
never derived from the code. Row IDs are read from the fixture files, not from the output."""
import csv
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CORPUS = ROOT / "data" / "corpus"
SECTIONS = CORPUS / "sections"
SEED = ROOT / "data" / "seed"
DATA = ROOT / "data" / "shifts"

# employees in data/shifts, one per DESIGN 5.21 test
CANADA_MIDNIGHT = "emp-1a2b3c01"   # test 1, day_start_time 00:00
CANADA_SIX = "emp-1a2b3c02"        # test 1, day_start_time 06:00
CANADA_WEEKEND = "emp-1a2b3c03"    # test 2
BC_CONTINUOUS = "emp-1a2b3c04"     # test 3, the shift over midnight alone
BC_INSIDE = "emp-1a2b3c05"         # test 3, with a shift inside its s. 1 day
ALBERTA_NO_DAY = "emp-1a2b3c06"    # test 4
CANADA_NO_DAY = "emp-1a2b3c07"     # test 4
ONTARIO_NO_TIME = "emp-1a2b3c08"   # test 4
PRIYA = "emp-1a2b3c09"             # test 5
ROLE_CHANGE = "emp-1a2b3c0a"       # test 6
MOVES_TO_ALBERTA = "emp-1a2b3c0b"  # test 7
CLOCK_CHANGE = "emp-1a2b3c0c"      # test 12
CLOCK_CHANGE_FULL = "emp-1a2b3c0d" # test 12, a whole 25-hour day (DESIGN 5.21, Found in the build)
# DESIGN 5.21, After verifier pass 1
CANADA_STRADDLE = "emp-1a2b3c0e"   # day_start 06:00, hours between midnight Saturday and 06:00 Sunday
CANADA_NO_STRADDLE = "emp-1a2b3c0f"  # day_start 06:00, no hours in that window
BC_INNER_NEXT_WEEK = "emp-1a2b3c10"  # outer Sat 22:00-Sun 03:00, inner Sun 01:30-02:30
BC_AT_MIDNIGHT = "emp-1a2b3c11"    # Thu 22:00-24:00, then Fri 01:00-02:00
ONTARIO_DAY_START_ROW = "emp-1a2b3c12"  # carries a day_start_time row Ontario does not use
ALBERTA_FARM = "emp-1a2b3c13"      # farm_or_ranch true, no day_start_time
ONTARIO_WEEK_AT_SIX = "emp-1a2b3c14"  # week starts Sunday 06:00; a shift Sun 02:00-05:00
WEEK_START_CHANGE = "emp-1a2b3c15"  # week start Sunday, then Monday from Sunday 18 Oct
# DESIGN 5.21, After verifier pass 2
CANADA_DAY_START_MOVES = "emp-1a2b3c16"  # 00:00, then 06:00 from Sun 11 Oct; a shift Sun 01:00-05:00
ALBERTA_DAY_START_MOVES = "emp-1a2b3c17"  # the same in Edmonton
ONTARIO_TO_ALBERTA_NIGHT = "emp-1a2b3c18"  # Toronto to Edmonton on Sun 18 Oct; Sat 22:00 to Sun 02:00 Toronto
CANADA_ROLE_AT_WEEK = "emp-1a2b3c19"  # day_start 06:00, role change on Sun 11 Oct, Sat 22:00 to Sun 04:00
BC_DAY_STACKS = "emp-1a2b3c1a"     # Sat 00:00-12:00 and Sat 13:00 to Sun 12:00
# DESIGN 5.21, After verifier pass 3
BC_A_AND_B = "emp-1a2b3c1b"        # Fri 9 Oct 08:00-16:00 and Fri 20:00 to Sat 04:00 (Vancouver)
ONTARIO_EDGE = "emp-1a2b3c1c"      # week starts Sunday 06:00; a shift Sun 4 Oct 02:00-05:00
BC_EDGE = "emp-1a2b3c1d"           # Sat 3 Oct 22:00 to Sun 4 Oct 03:00 (Vancouver)


def request(key: str, start: str, end: str, holidays=(), claimed=None) -> dict:
    return {"employee_key": key, "range": {"from": start, "to": end}, "general_holidays": list(holidays),
            "claimed_overtime_hours": claimed, "policy": None}


def month(key: str, claimed=None) -> dict:
    """October 2026 with Thanksgiving listed, as in DESIGN 5.20 test 1."""
    return request(key, "2026-10-01", "2026-10-31", ["2026-10-12"], claimed)


def rows(name: str, folder: Path = DATA) -> list[dict]:
    with (folder / name).open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def shift_rows(key: str) -> list[dict]:
    return [r for r in rows("shift.csv") if r["employee_key"] == key]


def attribute_row(key: str, attribute: str, value: str) -> str:
    [found] = [r["row_id"] for r in rows("attribute.csv")
               if (r["employee_key"], r["attribute"], r["value"]) == (key, attribute, value)]
    return found


def days(result: dict) -> dict[str, float]:
    """Every allocated statutory day across the segments: {date: hours}."""
    return {d["date"]: d["hours"] for s in result["segments"] for d in s["days"]}


def periods(result: dict) -> dict[tuple[str, str], float]:
    return {(p["start"], p["end"]): p["overtime"]["total"]
            for s in result["segments"] for p in s["result"]["periods"]}


def write_dataset(folder: Path, shifts: list[list[str]], attributes: list[list[str]]) -> Path:
    """A small Dataset D for the integrity tests, with the fixture's locations."""
    folder.mkdir(parents=True, exist_ok=True)
    _write(folder / "shift.csv", ["row_id", "employee_key", "start", "end", "supersedes"], shifts)
    _write(folder / "attribute.csv",
           ["row_id", "employee_key", "attribute", "value", "valid_from", "valid_to", "supersedes"], attributes)
    (folder / "location.csv").write_text((DATA / "location.csv").read_text(encoding="utf-8"), encoding="utf-8")
    return folder


def _write(path: Path, header: list[str], body: list[list[str]]) -> None:
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(header)
        writer.writerows(body)
