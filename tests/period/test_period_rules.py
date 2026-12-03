"""DESIGN 5.20 test 13: every threshold, cap and rate is read from the cited text at run time."""
from datetime import date
from pathlib import Path

import pytest
from period_ports import CORPUS, TextOverride
from period_records import ontario

from jurisengine.parser import parse_fixture
from jurisengine.period import calculate
from jurisengine.period.refusal import Refusal
from jurisengine.period.report import ground
from jurisengine.period.sections import CITATION

S22_1 = "on-esa-2000:s22(1)"


def week_4_to_10(result):
    return next(p for p in result["periods"] if p["start"] == "2026-10-04")["overtime"]["total"]


def test_13_changing_44_to_40_in_the_text_changes_the_week(ports):
    changed = TextOverride(ports, S22_1, lambda t: t.replace("in excess of 44 hours", "in excess of 40 hours"))
    assert week_4_to_10(calculate(ontario(), ports)) == 1
    assert week_4_to_10(calculate(ontario(), changed)) == 5


def test_13_removing_the_threshold_refuses_rule_not_read(ports):
    removed = TextOverride(ports, S22_1, lambda t: t.replace("in excess of 44 hours in each work week", ""))
    result = calculate(ontario(), removed)
    assert (result["status"], result["reason_code"]) == ("REFUSED", f"RULE_NOT_READ:{S22_1}")


def test_13_stated_threshold_missing_from_cited_text_fails_validate_numbers(ports):
    text = ports.provision_text(S22_1, date(2026, 10, 31))
    ground([("in excess of 44 hours in each work week", "ESA 2000, s. 22(1)", text)])
    with pytest.raises(Refusal) as refused:
        ground([("in excess of 40 hours in each work week", "ESA 2000, s. 22(1)", text)])
    assert refused.value.code == "UNGROUNDED_NUMBER"


def test_citation_labels_are_the_parsers():
    parsed = {}
    for path in sorted(Path(CORPUS).glob("*.txt")):
        parsed.update({p.id: p.citation for p in parse_fixture(path.read_text(encoding="utf-8")).provisions})
    assert {sid: parsed.get(sid) for sid in CITATION} == CITATION
