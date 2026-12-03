"""DESIGN 5.21 test 8: one exact-text test per refusal template, and every reason code raised in
period/ or shifts/ has a template. Period refusals run on the 5.20 demo record."""
import copy
import json
import re
from datetime import date

import pytest
from shift_helpers import CORPUS, ROOT

from jurisengine.period import calculate
from jurisengine.shifts import messages

DEMO = json.loads((ROOT / "data" / "period" / "priya_october.json").read_text(encoding="utf-8"))
MONTH = "2026-10-01..2026-10-31"


def record(**changes) -> dict:
    out = copy.deepcopy(DEMO)
    out.update(changes)
    first, last = out["range"]["from"], out["range"]["to"]
    out["daily_hours"] = {d: h for d, h in out["daily_hours"].items() if first <= d <= last}
    return out


def test_missing_parameter_template(ports):
    result = calculate(record(work_week_start=None, range={"from": "2026-10-01", "to": "2026-10-03"}), ports)
    assert result["reason_code"] == "MISSING_PARAMETER:work_week_start"
    assert result["message"] == ("MISSING_PARAMETER: work_week_start for CA-ON (ESA 2000, s. 1(1) 'work week'); "
                                 "needed to split 2026-10-01..2026-10-03")


def test_missing_parameter_role_checks_exemptions(ports):
    result = calculate(record(role=None), ports)
    assert result["message"] == ("MISSING_PARAMETER: role for CA-ON (O. Reg. 285/01 'exemption'); "
                                 f"needed to check exemptions {MONTH}")


def test_invalid_input_template(ports):
    result = calculate(record(range={"from": "2026-10-31", "to": "2026-10-01"}), ports)
    assert result["message"] == "INVALID_INPUT: range: from is after to"


def test_not_applicable_template(ports):
    result = calculate(record(role="manager"), ports)
    assert result["message"] == ("NOT_APPLICABLE: the overtime rules do not apply for CA-ON "
                                 f"(O. Reg. 285/01, s. 8(b)); the record's role is excluded; {MONTH}")


def test_not_covered_template(ports):
    result = calculate(record(exemption_review=None), ports)
    assert result["message"] == ("NOT_COVERED: exemption check for CA-ON (O. Reg. 285/01); the regulation is not "
                                 f"loaded and the record carries no review of it; {MONTH}")


def test_no_period_computed_template(ports):
    result = calculate(record(range={"from": "2026-10-06", "to": "2026-10-08"}), ports)
    assert result["message"] == ("NO_PERIOD_COMPUTED: no whole period to compute for CA-ON; "
                                 "gaps: 2026-10-04..2026-10-10 (partial week); 2026-10-06..2026-10-08")


def test_averaging_period_over_limit_template(ports):
    result = calculate(record(averaging={"weeks": 6, "first_period_starts": "2026-10-04"}), ports)
    assert result["message"] == ("AVERAGING_PERIOD_OVER_LIMIT: 6 weeks for CA-ON "
                                 f"(ESA 2000, s. 22(2)(b) 'does not exceed four weeks'); {MONTH}")


def test_outside_consolidation_template():
    shown = messages.message("OUTSIDE_CONSOLIDATION", {"date": "2026-10-01", "windows": ["2026-11-03/2026-11-12"]},
                             "CA-BC", MONTH)
    assert shown == ("OUTSIDE_CONSOLIDATION: 2026-10-01 for CA-BC is outside the text loaded "
                     f"(2026-11-03/2026-11-12); {MONTH}")


def test_jurisdiction_unresolved_template():
    shown = messages.message("JURISDICTION_UNRESOLVED", {"clarify": ["federal_work"], "considered": []}, None, MONTH)
    assert shown == f"JURISDICTION_UNRESOLVED: no single jurisdiction; clarify federal_work; {MONTH}"


def test_rule_not_read_template():
    detail = {"section_id": "on-esa-2000:s22(1)", "rule": "weekly", "wording": "in excess of {N} hours in each work week"}
    shown = messages.message("RULE_NOT_READ:on-esa-2000:s22(1)", detail, "CA-ON", MONTH)
    assert shown == ("RULE_NOT_READ: on-esa-2000:s22(1) for CA-ON; the wording 'in excess of {N} hours in each "
                     f"work week' was not found; {MONTH}")


def test_ungrounded_number_template():
    detail = {"citation": "ESA 2000, s. 22(1)", "statement": "over 45 hours", "numbers": ["45"]}
    shown = messages.message("UNGROUNDED_NUMBER", detail, "CA-ON", MONTH)
    assert shown == f"UNGROUNDED_NUMBER: 45 not in ESA 2000, s. 22(1) for CA-ON; {MONTH}"


def test_every_period_refusal_carries_its_message(ports):
    result = calculate(record(role="manager"), ports)
    assert result["message"] == messages.message(result["reason_code"], result["detail"], result["jurisdiction"],
                                                 MONTH, result["gaps"])


# Upper-case words in the sources that are statuses or flags, not refusal codes
NOT_REFUSALS = {"COMPUTED", "PARTIAL", "REFUSED", "ASSERTED", "ANSWERED", "WEEK_START_FIXED_BY_STATUTE", "POLICY_BELOW_STATUTE",
                "MISSING_PARAMETER", "SHA", "UTC", "JSON", "CSV", "IANA", "ISO"}
CODE = re.compile(r"[\"']([A-Z][A-Z_]{2,})(?::[^\"']*)?[\"']")


def _raised_codes() -> set[str]:
    found = set()
    for package in ("period", "shifts"):
        for path in (ROOT / "src" / "jurisengine" / package).glob("*.py"):
            found |= set(CODE.findall(path.read_text(encoding="utf-8")))
    return found - NOT_REFUSALS


def test_every_raised_code_has_a_template():
    codes = _raised_codes()
    assert "NOT_APPLICABLE" in codes and "INVALID_INPUT" in codes  # the scan finds codes
    assert codes <= set(messages.TEMPLATES), codes - set(messages.TEMPLATES)
    assert "MISSING_PARAMETER" in messages.TEMPLATES


def test_no_missing_input_code_is_left():
    for package in ("period", "shifts"):
        for path in (ROOT / "src" / "jurisengine" / package).glob("*.py"):
            assert "MISSING_INPUT" not in path.read_text(encoding="utf-8"), path.name


@pytest.mark.parametrize("parameter", sorted(messages.PARAMETERS))
def test_each_parameter_term_is_in_its_cited_section(parameter, ports):
    """A term quoted in a message is the cited section's own word, read at the instrument's read date."""
    read = {p.stem: date.fromisoformat(re.search(r"@read_date (\S+)", p.read_text(encoding="utf-8")).group(1))
            for p in CORPUS.glob("*.txt")}
    for source, term in messages.PARAMETERS[parameter][1].values():
        if ":" not in source:
            continue  # a regulation the corpus does not hold (O. Reg. 285/01): no text to check
        text = ports.provision_text(source, read[source.split(":")[0]])
        assert text and term in text, (parameter, source, term)


def test_hand_entered_hours_keep_the_0_to_24_check(ports):
    """DESIGN 5.21, Found in the build: only hours from shifts get the clock-change day's length."""
    hours = dict(DEMO["daily_hours"], **{"2026-10-05": 25})
    result = calculate(record(daily_hours=hours), ports)
    assert result["reason_code"] == "INVALID_INPUT:daily_hours"
    assert result["message"] == "INVALID_INPUT: daily_hours: hours must be a number from 0 to 24 on each date"


EMPTY_PART = re.compile(r": ;|: $|; ;|;\s*$|\(\)|:\s*:")


@pytest.mark.parametrize("changes", [
    {"averaging": {"weeks": 1, "first_period_starts": "2026-10-04"}},  # INVALID_INPUT:averaging (s. 22(2) least)
    {"averaging": {"weeks": 6, "first_period_starts": "2026-10-04"}},
    {"averaging": {"weeks": 2, "first_period_starts": "2026-10-05"}},
    {"role": "manager"}, {"role": None}, {"exemption_review": None}, {"work_week_start": None},
    {"range": {"from": "2026-10-06", "to": "2026-10-08"}}, {"range": {"from": "2026-10-31", "to": "2026-10-01"}},
    {"general_holidays": None}, {"unknown_field": 1},
], ids=lambda c: next(iter(c)))
def test_every_refusal_has_a_non_empty_reason(changes, ports):
    result = calculate(record(**changes), ports)
    assert result["status"] == "REFUSED"
    assert result["message"] and not EMPTY_PART.search(result["message"]), result["message"]
