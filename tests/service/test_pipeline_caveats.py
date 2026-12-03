"""An answer in a cell whose rule has exemptions in an un-ingested regulation carries a caveat
(DESIGN 5.7, review #38 B3)."""
from jurisengine.service.locale import load_locale

from test_pipeline import FakePorts, ask, ontario_worker


def test_an_overtime_answer_in_ontario_carries_the_regulation_caveat():
    ports = FakePorts(facts_by_person=ontario_worker(), cells={("overtime_weekly", "CA-ON"): "confirmed"})
    out = ask(ports, person="p1", employer="e1")
    assert out.status == "answer"
    assert out.caveats == [load_locale("en")["caveat.overtime_weekly.CA-ON"]]
    assert "285/01" not in out.text  # the caveat stays out of the validated text (D3)


def test_a_cell_without_a_caveat_key_has_none():
    ports = FakePorts(facts_by_person=ontario_worker(), topic="vacation",
                      cells={("vacation", "CA-ON"): "confirmed"})
    assert ask(ports, person="p1", employer="e1").caveats == []


def test_a_refusal_has_no_caveat():
    ports = FakePorts(facts_by_person=ontario_worker(), cells={("overtime_weekly", "CA-ON"): "not_applicable"})
    out = ask(ports, person="p1", employer="e1")
    assert (out.status, out.caveats) == ("refusal", [])
