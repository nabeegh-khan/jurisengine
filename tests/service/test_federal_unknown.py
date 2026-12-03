"""Review #38 B5: an employment whose federal status the record does not give (DESIGN 5.1)."""
from datetime import date

import pytest

from jurisengine.service.facts import Employment, Facts, Presence, Residence
from jurisengine.service.memory_ports import MemoryPorts
from jurisengine.service.resolver import resolve
from test_memory_ports import FIXTURE, SEED

AS_OF = date(2026, 11, 12)
START = date(2025, 1, 1)


def ontario_job(federal):
    return Facts((Employment("CA-ON", federal, "CA-ON", START, None),),
                 (Residence("CA-ON", "residence", START, None),),
                 (Presence("CA-ON", "head_office", START, None),))


def test_unknown_federal_status_is_unresolved_and_asks_for_it():
    r = resolve(ontario_job(None), AS_OF)
    assert (r.jurisdiction, r.reason) == (None, "JURISDICTION_UNRESOLVED")
    assert set(r.considered) == {"federal_work", "work_location"}
    assert r.clarify == ("federal_work",)


def test_known_provincial_status_still_resolves_to_the_province():
    assert resolve(ontario_job(False), AS_OF).jurisdiction == "CA-ON"


def test_unknown_beside_provincial_is_still_unresolved():
    # [False, None]: main read the unknown as provincial and answered under Ontario law.
    f = Facts((Employment("CA-ON", False, "CA-ON", START, None),
               Employment("CA-ON", None, None, START, None)), (), ())
    assert resolve(f, AS_OF).reason == "JURISDICTION_UNRESOLVED"


def ports_with_flag(tmp_path, flag):
    fixture = tmp_path / "on-test.txt"
    fixture.write_text(FIXTURE, encoding="utf-8")
    seed = tmp_path / "seed"
    seed.mkdir()
    for name, body in SEED.items():
        if name == "employment_event.csv":
            body = body.replace("hire,false,CA-ON", f"hire,{flag},CA-ON")
        (seed / name).write_text(body, encoding="utf-8")
    return MemoryPorts.from_files([fixture], seed, "en")


@pytest.mark.parametrize("flag,expected", [("", None), ("true", True), ("false", False)])
def test_memory_ports_read_a_blank_flag_as_unknown(tmp_path, flag, expected):
    assert ports_with_flag(tmp_path, flag).facts("p1", "e1").employments[0].federal_work is expected


def test_memory_ports_reject_a_flag_that_is_not_true_false_or_blank(tmp_path):
    with pytest.raises(ValueError, match="federal_work"):
        ports_with_flag(tmp_path, "yes").facts("p1", "e1")
