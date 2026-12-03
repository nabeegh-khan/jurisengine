"""Every cited section must be quoted in the answer (DESIGN D3, content check)."""
from jurisengine.grounding import quotes_section
from jurisengine.service.generator import Draft
from jurisengine.service.validator import validate_quotes

from test_pipeline import FakePorts, ask, ontario_worker

S22 = "Subject to subsection (3), an employer shall pay overtime for each hour worked in excess of 44 hours in each work week."


def test_the_whole_section_text_counts_as_quoted():
    assert quotes_section(f'ESA 2000, s. 22(1): "{S22}"', S22)


def test_eight_consecutive_words_count_as_quoted_and_whitespace_is_collapsed():
    assert quotes_section("... shall pay overtime for each   hour worked\nin excess ...", S22)


def test_a_section_cited_but_not_quoted_is_not_supported():
    assert not quotes_section("ESA 2000, s. 22(1): overtime after the threshold.", S22)


def test_a_short_section_must_be_quoted_whole():
    assert quotes_section('s. 31: "Repealed."', "Repealed.")
    assert not quotes_section("s. 31: nothing", "Repealed.")


def test_validate_quotes_names_each_unquoted_citation():
    answer = f'"{S22}"'
    assert validate_quotes(answer, [("on:s22(1)", S22), ("on:s22(2)", "Overtime pay is one and one-half times.")]) == [
        ("on:s22(2)", "unquoted_citation")]


def test_the_pipeline_refuses_an_answer_that_cites_without_quoting():
    def cites_without_quoting(hits, jurisdiction, as_of, locale):
        return Draft("ESA 2000, s. 22(1): you are owed overtime after the weekly threshold.", ["on-esa-2000:s22(1)"])

    out = ask(FakePorts(facts_by_person=ontario_worker()), person="p1", employer="e1",
              generate=cites_without_quoting)
    assert (out.status, out.reason_code) == ("refusal", "CITATION_INVALID")
    validate = [s for s in out.trace if s["step"] == "validate"][0]
    assert validate["problems"] == [["on-esa-2000:s22(1)", "unquoted_citation"]]


def test_a_section_of_exactly_eight_words_must_appear_whole():
    eight = "one two three four five six seven eight"
    assert quotes_section(f"x {eight} y", eight)
    assert not quotes_section("one two three four five six seven", eight)


def test_a_match_on_the_last_window_only_counts():
    words = "alpha beta gamma delta epsilon zeta eta theta iota"
    assert quotes_section("beta gamma delta epsilon zeta eta theta iota", words)

