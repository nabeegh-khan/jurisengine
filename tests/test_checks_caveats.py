"""Caveat keys name confirmed topic cells (DESIGN 5.7, review #38 B3)."""
import json
from pathlib import Path

from jurisengine.checks.locales import check_locales
from jurisengine.reference import REASON_CODES

ROOT = Path(__file__).resolve().parents[1]
CELLS = [{"topic": "overtime_weekly", "jurisdiction": "CA-ON", "status": "confirmed"},
         {"topic": "overtime_daily", "jurisdiction": "CA-ON", "status": "not_applicable"}]


def snapshot():
    return {"reason_code": [{"code": c} for c in REASON_CODES if c != "JURISDICTION_UNRESOLVED"],
            "topic_cell": CELLS}


def strings(**extra):
    base = {f"reason.{c}": "x" for c in REASON_CODES if c != "JURISDICTION_UNRESOLVED"}
    base |= {f"topic.{c['topic']}": "x" for c in CELLS}  # DESIGN 5.16: every topic with a cell is named
    return base | extra


def test_a_caveat_on_a_confirmed_cell_passes():
    assert check_locales(snapshot(), {"en": strings(**{"caveat.overtime_weekly.CA-ON": "x"})}) == []


def test_a_caveat_on_a_cell_that_is_not_confirmed_is_a_problem():
    problems = check_locales(snapshot(), {"en": strings(**{"caveat.overtime_daily.CA-ON": "x"})})
    assert problems == ["locale en: caveat.overtime_daily.CA-ON names no confirmed topic cell"]


def test_a_caveat_on_an_unknown_cell_is_a_problem():
    problems = check_locales(snapshot(), {"en": strings(**{"caveat.overtime_weekly.CA-QC": "x"})})
    assert problems == ["locale en: caveat.overtime_weekly.CA-QC names no confirmed topic cell"]


def test_the_shipped_locale_has_a_caveat_for_every_confirmed_overtime_cell():
    import csv
    locale = json.loads((ROOT / "locales" / "en.json").read_text(encoding="utf-8"))
    with (ROOT / "data" / "seed" / "topic_cell.csv").open(encoding="utf-8") as f:
        expected = {f"caveat.{r['topic']}.{r['jurisdiction']}" for r in csv.DictReader(f)
                    if r["topic"].startswith("overtime") and r["status"] == "confirmed"}
    assert len(expected) == 12  # weekly: ON, BC, CA, AB, NB; daily: BC, CA, AB; averaging: ON, BC, CA, AB
    # plus the one non-overtime caveat, the non-compete in-force date (DESIGN 5.24)
    assert {k for k in locale if k.startswith("caveat.")} == expected | {"caveat.non_compete.CA-ON"}


def test_a_snapshot_without_topic_cells_does_not_judge_caveats():
    snap = {"reason_code": snapshot()["reason_code"]}
    assert check_locales(snap, {"en": strings(**{"caveat.anything.CA-ZZ": "x"})}) == []

