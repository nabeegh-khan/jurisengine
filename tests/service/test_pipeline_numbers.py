"""The pipeline refuses an answer whose numbers its cited sections do not state (DESIGN D3, #38 B6).
The generators quote the section, so only the number check is under test here."""
from jurisengine.service.generator import Draft

from test_pipeline import FakePorts, ask, ontario_worker


def wrong_threshold(hits, jurisdiction, as_of, locale):
    return Draft("ESA 2000, s. 22(1): \"Overtime after 44 hours.\" So overtime starts after 40 hours.", ["on-esa-2000:s22(1)"])


def faithful(hits, jurisdiction, as_of, locale):
    return Draft("ESA 2000, s. 22(1): \"Overtime after 44 hours.\"", ["on-esa-2000:s22(1)"])


def test_a_number_the_cited_section_does_not_state_is_refused():
    out = ask(FakePorts(facts_by_person=ontario_worker()), person="p1", employer="e1",
              generate=wrong_threshold)
    assert (out.status, out.reason_code) == ("refusal", "CITATION_INVALID")
    validate = [s for s in out.trace if s["step"] == "validate"][0]
    assert validate["problems"] == [["", "ungrounded_number:40"]]


def test_a_number_the_cited_section_states_is_answered():
    out = ask(FakePorts(facts_by_person=ontario_worker()), person="p1", employer="e1", generate=faithful)
    assert (out.status, out.reason_code) == ("answer", None)
