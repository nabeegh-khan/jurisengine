"""Review B1 (#38), DESIGN 5.6: an absent rule is answered from its sibling topic, with a
line saying the rule is absent; NOT_APPLICABLE only when no sibling applies."""
import csv
import json
from pathlib import Path

from jurisengine.service.cli import main
from jurisengine.service.locale import load_locale
from test_pipeline import S22, FakePorts, ask

ROOT = Path(__file__).resolve().parents[2]
CORPUS, SEED = str(ROOT / "data" / "corpus"), str(ROOT / "data" / "seed")


def run_ask(capsys, jurisdiction, question):
    assert main(["ask", "--fixtures", CORPUS, "--seed", SEED, "--jurisdiction", jurisdiction, question]) == 0
    return capsys.readouterr().out


def test_ontario_daily_hours_question_gets_the_weekly_rule(capsys):
    out = run_ask(capsys, "CA-ON", "I worked 10 hours a day for 5 days, 50 hours this week. How much overtime am I owed?")
    assert out.splitlines()[0] == "status: answer  jurisdiction: CA-ON  reason: -"
    assert "  cite: ESA 2000, s. 22(1) [on-esa-2000:s22(1)]" in out
    assert "fallback=overtime_weekly" in out
    assert load_locale("en")["absent.overtime_daily.CA-ON"] in out


def test_bc_severance_question_gets_compensation_for_length_of_service(capsys):
    out = run_ask(capsys, "CA-BC", "I was let go after 8 years. How much severance am I entitled to?")
    assert out.splitlines()[0] == "status: answer  jurisdiction: CA-BC  reason: -"
    assert "[bc-esa-1996:s63(1)]" in out
    assert load_locale("en")["absent.severance_pay.CA-BC"] in out


def test_a_sibling_answer_opens_with_the_absent_line():
    locale = {**load_locale("en"), "absent.overtime_daily.CA-ON": "No daily rule here."}
    ports = FakePorts(topic="overtime_daily", pinned=[S22],
                      cells={("overtime_daily", "CA-ON"): "not_applicable", ("overtime_weekly", "CA-ON"): "confirmed"})
    out = ask(ports, jurisdiction="CA-ON", locale=locale)
    assert (out.status, out.citations[0]["section_id"]) == ("answer", "on-esa-2000:s22(1)")
    assert out.text.startswith("No daily rule here.\n")
    topic_step = [s for s in out.trace if s["step"] == "topic"][0]
    assert (topic_step["topic"], topic_step["fallback"]) == ("overtime_daily", "overtime_weekly")


def test_guard_no_confirmed_sibling_or_no_line_is_still_not_applicable():
    cells = {("overtime_daily", "CA-ON"): "not_applicable", ("overtime_weekly", "CA-ON"): "needs_read"}
    assert ask(FakePorts(topic="overtime_daily", cells=cells), jurisdiction="CA-ON").reason_code == "NOT_APPLICABLE"
    cells[("overtime_weekly", "CA-ON")] = "confirmed"
    locale = {k: v for k, v in load_locale("en").items() if not k.startswith("absent.")}
    out = ask(FakePorts(topic="overtime_daily", cells=cells), jurisdiction="CA-ON", locale=locale)
    assert out.reason_code == "NOT_APPLICABLE"


def test_every_not_applicable_cell_whose_topic_has_a_sibling_has_it_confirmed_and_a_locale_line():
    fallback = json.loads((ROOT / "data" / "topic_rules" / "fallback.json").read_text(encoding="utf-8"))
    cells = {(r["topic"], r["jurisdiction"]): r["status"]
             for r in csv.DictReader(open(ROOT / "data" / "seed" / "topic_cell.csv", encoding="utf-8"))}
    locale = load_locale("en")
    for (topic, jurisdiction), status in cells.items():
        if status == "not_applicable" and topic in fallback:
            assert cells.get((fallback[topic], jurisdiction)) == "confirmed", (topic, jurisdiction)
            assert f"absent.{topic}.{jurisdiction}" in locale, (topic, jurisdiction)


def test_guard_the_absent_line_is_not_added_to_an_answer_without_citations():
    """The line explains a quoted rule; with nothing cited the validator refuses as usual."""
    from jurisengine.service.generator import Draft

    def cite_nothing(hits, jurisdiction, as_of, locale):
        return Draft("nothing", [])
    locale = {**load_locale("en"), "absent.overtime_daily.CA-ON": "No daily rule here."}
    ports = FakePorts(topic="overtime_daily", pinned=[S22],
                      cells={("overtime_daily", "CA-ON"): "not_applicable", ("overtime_weekly", "CA-ON"): "confirmed"})
    out = ask(ports, jurisdiction="CA-ON", locale=locale, generate=cite_nothing)
    assert (out.status, out.reason_code) == ("refusal", "CITATION_INVALID")
    assert "No daily rule here." not in out.text


def test_absent_lines_carry_no_numbers_or_section_references():
    """DESIGN 5.6: numeric grounding and D3 judge only the quoted provisions, so the line that
    states an absent rule may not carry a number or a section reference of its own."""
    import re

    lines = {k: v for k, v in load_locale("en").items() if k.startswith("absent.")}
    assert lines, "no absent.* lines to check"
    for key, value in lines.items():
        assert not re.search(r"\d", value), key
        assert not re.search(r"\bss?\.\s|\bsection\b", value, re.IGNORECASE), key


def test_the_absent_line_is_validated_with_the_answer():
    """DESIGN 5.6: the line is part of the answer text before validation, so a number it states
    must appear in a cited section (D3 numeric grounding)."""
    locale = {**load_locale("en"), "absent.overtime_daily.CA-ON": "Overtime starts after 40 hours. The weekly rule:"}
    ports = FakePorts(topic="overtime_daily", pinned=[S22],
                      cells={("overtime_daily", "CA-ON"): "not_applicable", ("overtime_weekly", "CA-ON"): "confirmed"})
    out = ask(ports, jurisdiction="CA-ON", locale=locale)
    assert (out.status, out.reason_code) == ("refusal", "CITATION_INVALID")
    validate = [s for s in out.trace if s["step"] == "validate"][-1]
    assert ["", "ungrounded_number:40"] in validate["problems"]


def test_the_bc_absent_line_and_err05_keep_the_required_notice_length():
    """BC ESA s. 63(3)(a) discharges the liability only by notice of the length it sets; a
    rebase once restored older wording that dropped this (verifier pass 1 on B4)."""
    line = load_locale("en")["absent.severance_pay.CA-BC"]
    assert "of the length the Act sets" in line and "shorter written notice combined with money" in line
    err05 = [r for r in csv.DictReader(open(ROOT / "data" / "seed" / "error_case.csv", encoding="utf-8"))
             if r["id"] == "err05"][0]
    assert "required length" in err05["correct_value"]
