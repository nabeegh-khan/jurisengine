"""Answer templates carry no digits: every number in an answer must come from a cited
section (DESIGN D3), so a digit in a template would refuse every answer."""
import json
from pathlib import Path

from jurisengine.checks.locales import check_locales

ROOT = Path(__file__).resolve().parents[1]


def test_a_digit_in_an_answer_template_is_a_problem():
    problems = check_locales({}, {"en": {"answer.disclaimer": "Not legal advice (version 2)."}})
    assert problems == ["locale en: answer.disclaimer has a digit; answer numbers must come from cited sections"]


def test_the_shipped_answer_templates_are_digit_free():
    locale = json.loads((ROOT / "locales" / "en.json").read_text(encoding="utf-8"))
    assert check_locales({}, {"en": locale}) == []


def test_a_silent_line_must_name_a_not_applicable_cell():
    # DESIGN 5.24 (verifier pass 2 on #150): a mistyped silent key would fall back to the generic text
    snapshot = {"topic_cell": [{"topic": "non_compete", "jurisdiction": "CA-BC", "status": "not_applicable"},
                               {"topic": "non_compete", "jurisdiction": "CA-ON", "status": "confirmed"}]}
    strings = {"topic.non_compete": "x", "silent.non_compete.CA-BC": "ok",
               "silent.non_compete.CA-ON": "names a confirmed cell", "silent.non_compete.CA-BX": "typo"}
    problems = [p for p in check_locales(snapshot, {"en": strings}) if "silent." in p]
    assert problems == ["locale en: silent.non_compete.CA-BX names no not_applicable topic cell",
                        "locale en: silent.non_compete.CA-ON names no not_applicable topic cell"]
