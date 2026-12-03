"""Every quoted span is verbatim (S5a, DESIGN D3): a template quote line must be a substring
of its cited section's stored text, whitespace collapsed. Red first."""
from jurisengine.grounding import nonverbatim_quotes
from jurisengine.service.generator import Draft

from test_pipeline import FakePorts, ask, ontario_worker

LABEL = "ESA 2000, s. 22(1)"
S22 = ("Subject to subsection (3), an employer shall pay overtime for each hour worked "
       "in excess of 44 hours in each work week.")
CITED = [("on:s22(1)", LABEL, S22)]


def test_the_whole_section_quoted_is_verbatim():
    assert nonverbatim_quotes(f'Intro line.\n{LABEL}: "{S22}"\nNot legal advice.', CITED) == []


def test_a_part_of_the_section_quoted_is_verbatim_and_whitespace_is_collapsed():
    part = "an employer shall pay overtime for each  hour worked"
    assert nonverbatim_quotes(f'{LABEL}: "{part}"', CITED) == []


def test_a_real_run_with_an_invented_sentence_in_the_same_quote_is_not_verbatim():
    padded = f"{S22} Managers are always owed double time."
    assert nonverbatim_quotes(f'{LABEL}: "{padded}"', CITED) == ["on:s22(1)"]


def test_a_changed_word_is_not_verbatim():
    assert nonverbatim_quotes(f'{LABEL}: "{S22.replace("44", "40")}"', CITED) == ["on:s22(1)"]


def test_lines_that_are_not_template_quotes_are_not_checked():
    assert nonverbatim_quotes(f"{LABEL} says overtime is owed after the threshold.", CITED) == []


def test_the_pipeline_refuses_a_padded_quote():
    text = 'Overtime after 44 hours.'  # the FakePorts S22 text

    def pads_the_quote(hits, jurisdiction, as_of, locale):
        return Draft(f'ESA 2000, s. 22(1): "{text} It is paid at double time after 44 hours."',
                     ["on-esa-2000:s22(1)"])

    out = ask(FakePorts(facts_by_person=ontario_worker()), person="p1", employer="e1",
              generate=pads_the_quote)
    assert (out.status, out.reason_code) == ("refusal", "CITATION_INVALID")
    validate = [s for s in out.trace if s["step"] == "validate"][0]
    assert ["on-esa-2000:s22(1)", "nonverbatim_quote"] in validate["problems"]


def test_the_extractive_answer_still_passes():
    out = ask(FakePorts(facts_by_person=ontario_worker()), person="p1", employer="e1")
    assert (out.status, out.reason_code) == ("answer", None)
