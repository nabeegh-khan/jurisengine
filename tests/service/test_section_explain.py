"""DESIGN 5.29: "what does s. N say" is answered from that exact section in the resolved jurisdiction;
an absent or out-of-force section is refused (5.15); a named Act that does not match is refused."""
import json
from datetime import date
from pathlib import Path

import pytest

from jurisengine.service.adapters import open_ports
from jurisengine.service.explain import explain_query
from jurisengine.service.pipeline import Request, answer

ROOT = Path(__file__).resolve().parents[2]
LOCALE = json.loads((ROOT / "locales" / "en.json").read_text(encoding="utf-8"))
AS_OF = date(2026, 11, 12)
WHO = {"CA-ON": ("p-ana", "e-on"), "CA-BC": ("p-ben", "e-bc")}


@pytest.fixture(scope="module")
def ports():
    with open_ports("memory", ROOT / "data" / "corpus", ROOT / "data" / "seed", "en") as p:
        yield p


def ask(ports, question, jurisdiction="CA-ON"):
    person, employer = WHO[jurisdiction]
    return answer(Request(question, person, employer, None, AS_OF), ports, LOCALE)


def test_what_does_a_section_say_is_answered_from_that_section_only(ports):
    out = ask(ports, "What does s. 67.2 say?")
    assert out.status == "answer" and out.jurisdiction == "CA-ON"
    assert [c["section_id"] for c in out.citations] == ["on-esa-2000:s67.2"]
    assert "No employer shall enter into an employment contract" in out.text
    steps = [s["step"] for s in out.trace]
    assert {"step": "explain", "section": "on-esa-2000:s67.2"} in out.trace and "topic" not in steps


def test_explain_with_the_jurisdictions_own_act_name(ports):
    out = ask(ports, "Explain section 40 of the Employment Standards Act", "CA-BC")
    assert out.status == "answer" and [c["section_id"] for c in out.citations] == ["bc-esa-1996:s40"]


def test_an_absent_section_is_refused_as_5_15_says(ports):
    out = ask(ports, "What does section 999 say?")
    assert (out.status, out.reason_code) == ("refusal", "NO_SUPPORT")
    assert out.text == LOCALE["absent_section"].format(sections="999")


@pytest.mark.parametrize("act", ["the Criminal Code", "the Canada Labour Code"])
def test_a_named_act_that_does_not_match_is_refused(ports, act):
    out = ask(ports, f"What does section 22 of {act} say?")
    assert (out.status, out.reason_code) == ("refusal", "NO_SUPPORT")
    assert out.text == LOCALE["explain.act_not_matched"].format(jurisdiction="Ontario", acts="ESA 2000")
    assert out.citations == []


@pytest.mark.parametrize("question, number", [("What does s. 67.2 say?", "67.2"),
                                              ("Please explain section 22(1).", "22"),
                                              ("what does section 40 of the ESA 2000 mean", "40"),
                                              ("Explain s. 22 of the Act", "22")])
def test_the_shape_is_read(question, number):
    assert explain_query(question).number == number


@pytest.mark.parametrize("question", ["What does section 22 say about my 46 hours this week?",
                                      "What does section 22 of the Employment Standards Act say about overtime?",
                                      "Explain section 22 of the ESA and how it applies to me",
                                      "What do ss. 22 and 23 say?", "How much overtime am I owed?",
                                      "I am a supervisor. What does section 22 say?"])
def test_other_shapes_are_not_explanations(question):
    assert explain_query(question) is None


def test_memory_section_hit_gives_citation_and_text_and_none_out_of_force(ports):
    hit = ports.section_hit("on-esa-2000:s67.2", AS_OF)
    assert hit.section_id == "on-esa-2000:s67.2" and "67.2" in hit.citation and hit.text
    assert ports.section_hit("on-esa-2000:s67.2", date(2020, 1, 1)) is None
    assert ports.section_hit("on-esa-2000:s999", AS_OF) is None



# Blind pass 1 on #174 (15 Nov).

WHO.update({"CA": ("p-chen", "e-bank"), "CA-AB": ("p-abw", "e-abw")})


@pytest.mark.parametrize("question, jurisdiction", [
    ("What does section 22 of the Code say?", "CA-ON"),     # Ontario's statute is an Act
    ("What does section 169 of the Act say?", "CA"),        # the federal statute is a Code
    ("What does section 21 of the Act say?", "CA-AB"),      # Alberta's statute is a Code
])
def test_the_act_or_the_code_must_be_the_kind_of_statute_loaded(ports, question, jurisdiction):
    out = ask(ports, question, jurisdiction)
    assert (out.status, out.reason_code) == ("refusal", "NO_SUPPORT")


@pytest.mark.parametrize("question, jurisdiction, section", [
    ("Explain section 22 of the ESA", "CA-ON", "on-esa-2000:s22"),
    ("What does section 22 of the Employment Standards Act, 2000 say?", "CA-ON", "on-esa-2000:s22"),
    ("What does section 22 of the Ontario Employment Standards Act say?", "CA-ON", "on-esa-2000:s22"),
    ("What does section 22 of the ESA, 2000 say?", "CA-ON", "on-esa-2000:s22"),
    ("What does section 40 of the employment standards act of british columbia say?", "CA-BC", "bc-esa-1996:s40"),
    ("What does section 22 of the Act require?", "CA-ON", "on-esa-2000:s22"),
    ("What does section 22 of the ESA state?", "CA-ON", "on-esa-2000:s22"),
    ("What does section 169 of the Code say?", "CA", "ca-clc-1985:s169"),
])
def test_common_names_and_verbs_are_answered(ports, question, jurisdiction, section):
    out = ask(ports, question, jurisdiction)
    assert out.status == "answer", (question, out.reason_code)
    assert [c["section_id"] for c in out.citations] == [section]


def test_a_subsection_question_is_answered_from_that_subsection(ports):
    out = ask(ports, "What does s. 22(1) say?")
    assert out.status == "answer" and [c["section_id"] for c in out.citations] == ["on-esa-2000:s22(1)"]


def test_one_number_in_two_loaded_instruments_asks_which_act():
    from jurisengine.service.explain import ExplainQuery, answer_section
    from jurisengine.service.generator import Retrieved
    from jurisengine.service.pipeline import Request as Req

    class TwoActs:
        def section_hit(self, section_id, as_of):
            return Retrieved(section_id, f"{section_id.split(':')[0].upper()}, s. 8", "Text.", 0.0)

    out = answer_section(ExplainQuery("8", None, ""), Req("What does s. 8 say?", None, None, "CA-ON", AS_OF),
                         TwoActs(), LOCALE, None, "CA-ON", ["on-esa-2000", "on-reg-285"], [], [], {})
    assert (out.status, out.reason_code) == ("refusal", "NO_SUPPORT")
    assert out.text == LOCALE["explain.ambiguous"].format(citations="ON-ESA-2000, s. 8; ON-REG-285, s. 8")


@pytest.mark.parametrize("question, jurisdiction", [
    ("What does section 40 of the Ontario Employment Standards Act say?", "CA-BC"),
    ("What does section 22 of the British Columbia ESA say?", "CA-ON"),
    ("What does section 21 of the Alberta Employment Standards Code say?", "CA"),
])
def test_an_act_named_with_another_jurisdiction_is_refused(ports, question, jurisdiction):
    out = ask(ports, question, jurisdiction)
    assert (out.status, out.reason_code) == ("refusal", "NO_SUPPORT")


# Blind pass 2 on #174 (15 Nov): the year names the Act; "federal" is a place; a missing subsection is refused.

@pytest.mark.parametrize("question, jurisdiction", [
    ("What does section 40 of the Employment Standards Act, 2000 say?", "CA-BC"),
    ("What does section 40 of the ESA 2000 say?", "CA-BC"),
    ("What does section 22 of the Employment Standards Act, 1996 say?", "CA-ON"),
    ("What does section 22 of the ESA 1996 say?", "CA-ON"),
    ("What does section 22 of the federal Act say?", "CA-ON"),
    ("What does section 22 of the federal Employment Standards Act say?", "CA-ON"),
    ("What does section 21 of the federal Code say?", "CA-AB"),
])
def test_a_year_or_federal_that_names_another_act_is_refused(ports, question, jurisdiction):
    out = ask(ports, question, jurisdiction)
    assert (out.status, out.reason_code) == ("refusal", "NO_SUPPORT"), question


def test_the_right_year_is_answered(ports):
    assert ask(ports, "What does section 40 of the ESA 1996 say?", "CA-BC").status == "answer"
    assert ask(ports, "What does section 169 of the federal Code say?", "CA").status == "answer"


@pytest.mark.parametrize("question, label", [("What does s. 22(99) say?", "22(99)"),
                                             ("What does section 22(1)(a) say?", "22(1)(a)")])
def test_a_subsection_that_does_not_exist_is_refused_naming_it(ports, question, label):
    out = ask(ports, question)
    assert (out.status, out.reason_code) == ("refusal", "NO_SUPPORT")
    assert out.text == LOCALE["absent_section"].format(sections=label) and out.citations == []


# Blind pass 3 on #174 (15 Nov).

@pytest.mark.parametrize("question", ["Explain s. 22 of the ESA please",
                                      "What does section 22 of the ESA for managers say?"])
def test_text_after_the_act_name_is_not_an_explanation(question):
    assert explain_query(question) is None


def test_a_statute_name_matches_only_that_statutes_own_instrument():
    from jurisengine.service.explain import act_matches
    assert act_matches("esa", "ESA 2000, s. 22", "CA-ON", "on-esa-2000:s22")
    assert not act_matches("esa", "O. Reg. 285/01, s. 8", "CA-ON", "on-reg-285-01:s8")


def test_an_explanation_carries_no_topic_caveat(ports):
    out = ask(ports, "What does s. 22 say?")
    assert out.status == "answer" and out.caveats == []


# #175 item 7 (15 Nov): abbreviations and possessives name the Act; another place's abbreviation is refused.

@pytest.mark.parametrize("question, jurisdiction, section", [
    ("What does section 22 of Ontario's ESA say?", "CA-ON", "on-esa-2000:s22"),
    ("What does section 22 of the ESA, S.O. 2000 say?", "CA-ON", "on-esa-2000:s22"),
    ("What does section 40 of the B.C. ESA say?", "CA-BC", "bc-esa-1996:s40"),
    ("What does section 40 of the ESA, R.S.B.C. 1996 say?", "CA-BC", "bc-esa-1996:s40"),
    ("What does section 169 of the Canada Labour Code, RSC 1985 say?", "CA", "ca-clc-1985:s169"),
])
def test_an_abbreviation_or_possessive_of_the_own_statute_is_answered(ports, question, jurisdiction, section):
    out = ask(ports, question, jurisdiction)
    assert out.status == "answer", (question, out.reason_code)
    assert [c["section_id"] for c in out.citations] == [section]


@pytest.mark.parametrize("question, jurisdiction", [
    ("What does section 22 of the B.C. ESA say?", "CA-ON"),
    ("What does section 40 of the ESA, S.O. 2000 say?", "CA-BC"),
    ("What does section 22 of the ESA, R.S.C. 1985 say?", "CA-ON"),
    ("What does section 40 of Ontario's ESA say?", "CA-BC"),
])
def test_another_jurisdictions_abbreviation_is_refused(ports, question, jurisdiction):
    out = ask(ports, question, jurisdiction)
    assert (out.status, out.reason_code) == ("refusal", "NO_SUPPORT"), question



# Blind pass 1 on #183 (15 Nov).

@pytest.mark.parametrize("question, jurisdiction, section", [
    ("What does section 22 of the ESA, S.O. 2000, c. 41 say?", "CA-ON", "on-esa-2000:s22"),
    ("What does section 40 of the ESA, RSBC 1996, c 113 say?", "CA-BC", "bc-esa-1996:s40"),
    ("What does section 21 of the ESC, R.S.A. 2000, c. E-9 say?", "CA-AB", "ab-esc-2000:s21"),
    ("What does section 169 of the CLC, R.S.C. 1985, c. L-2 say?", "CA", "ca-clc-1985:s169"),
    ("What does section 22 of the E.S.A. say?", "CA-ON", "on-esa-2000:s22"),
    ("What does section 21 of the E.S.C. say?", "CA-AB", "ab-esc-2000:s21"),
    ("What does section 22 of the ESA (Ontario) say?", "CA-ON", "on-esa-2000:s22"),
    ("What does section 21 of the Alta. ESC say?", "CA-AB", "ab-esc-2000:s21"),
    ("What does section 21 of Alberta's ESC say?", "CA-AB", "ab-esc-2000:s21"),
])
def test_full_citations_initials_and_brackets_of_the_own_statute_are_answered(ports, question, jurisdiction, section):
    out = ask(ports, question, jurisdiction)
    assert out.status == "answer", (question, out.reason_code)
    assert [c["section_id"] for c in out.citations] == [section]


@pytest.mark.parametrize("question, jurisdiction", [
    ("What does section 22 of the ESA, R.S.B.C. 1996, c. 113 say?", "CA-ON"),
    ("What does section 22 of the N.B. ESA say?", "CA-ON"),
    ("What does section 21 of the ESC, S.O. 2000, c. 41 say?", "CA-AB"),
])
def test_another_or_an_unloaded_jurisdictions_citation_is_refused(ports, question, jurisdiction):
    out = ask(ports, question, jurisdiction)
    assert (out.status, out.reason_code) == ("refusal", "NO_SUPPORT"), question


def test_another_jurisdictions_abbreviation_is_caught_by_the_rule_itself():
    from jurisengine.service.explain import _names_another_place
    assert _names_another_place("esa, s.b.c.", "CA-ON") and _names_another_place("bc's esa", "CA-ON")
    assert not _names_another_place("esa, s.o. 2000", "CA-ON")



# Blind pass 2 on #183 (15 Nov): a chapter names the Act within its volume.

@pytest.mark.parametrize("question, jurisdiction", [
    ("What does section 22 of the ESA, S.O. 2000, c. 113 say?", "CA-ON"),
    ("What does section 22 of the ESA, c. 113 say?", "CA-ON"),
    ("What does section 40 of the ESA, c. 41 say?", "CA-BC"),
    ("What does section 169 of the CLC, c. E-9 say?", "CA"),
    ("What does section 21 of the ESC, c. L-2 say?", "CA-AB"),
])
def test_another_acts_chapter_is_refused(ports, question, jurisdiction):
    out = ask(ports, question, jurisdiction)
    assert (out.status, out.reason_code) == ("refusal", "NO_SUPPORT"), question


@pytest.mark.parametrize("question, jurisdiction, section", [
    ("What does section 22 of the ESA, ch. 41 say?", "CA-ON", "on-esa-2000:s22"),
    ("What does section 22 of the ESA, chapter 41 say?", "CA-ON", "on-esa-2000:s22"),
    ("What does section 22 of the ESA, SO 2000, c 41 say?", "CA-ON", "on-esa-2000:s22"),
    ("What does section 22 of the Employment Standards Act, 2000, SO 2000, c 41 say?", "CA-ON", "on-esa-2000:s22"),
    ("What does section 22 of the E.S.A., S.O. 2000 say?", "CA-ON", "on-esa-2000:s22"),
    ("What does section 22 of the E.S.A., c. 41 say?", "CA-ON", "on-esa-2000:s22"),
    ("What does section 40 of the E.S.A., R.S.B.C. 1996 say?", "CA-BC", "bc-esa-1996:s40"),
    ("What does section 21 of the E.S.C., c. E-9 say?", "CA-AB", "ab-esc-2000:s21"),
])
def test_the_own_chapter_and_volume_forms_are_answered(ports, question, jurisdiction, section):
    out = ask(ports, question, jurisdiction)
    assert out.status == "answer", (question, out.reason_code)
    assert [c["section_id"] for c in out.citations] == [section]


def test_bare_so_sa_sc_are_not_abbreviations():
    from jurisengine.service.explain import _names_another_place
    assert not _names_another_place("esa so", "CA-BC")
    assert not _names_another_place("esa sa", "CA-ON")
    assert not _names_another_place("esa sc", "CA-ON")



# Blind pass 3 on #183 (15 Nov): every listed abbreviation answers for its own jurisdiction and is
# refused for another; CHAPTERS is the corpus headers' chapters; dash variants fold.

@pytest.mark.parametrize("question, jurisdiction, section", [
    ("What does section 22 of the Ont. ESA say?", "CA-ON", "on-esa-2000:s22"),
    ("What does section 22 of the ESA, R.S.O. 2000 say?", "CA-ON", "on-esa-2000:s22"),
    ("What does section 21 of the ESC, S.A. 2000 say?", "CA-AB", "ab-esc-2000:s21"),
    ("What does section 169 of the Canada Labour Code, S.C. 1985 say?", "CA", "ca-clc-1985:s169"),
    ("What does section 21 of the ESC, c. E\u20139 say?", "CA-AB", "ab-esc-2000:s21"),
    ("What does section 169 of the CLC, c. L\u20112 say?", "CA", "ca-clc-1985:s169"),
])
def test_each_listed_abbreviation_and_dash_form_answers_its_own(ports, question, jurisdiction, section):
    out = ask(ports, question, jurisdiction)
    assert out.status == "answer", (question, out.reason_code)
    assert [c["section_id"] for c in out.citations] == [section]


@pytest.mark.parametrize("question, jurisdiction", [
    ("What does section 40 of the Ont. ESA say?", "CA-BC"),
    ("What does section 40 of the ESA, R.S.O. 2000 say?", "CA-BC"),
    ("What does section 22 of the ESA, S.A. 2000 say?", "CA-ON"),
    ("What does section 22 of the ESA, S.C. 2000 say?", "CA-ON"),
    ("What does section 22 of the B.C. ESA say?", "CA-ON"),
])
def test_each_listed_abbreviation_is_refused_for_another(ports, question, jurisdiction):
    out = ask(ports, question, jurisdiction)
    assert (out.status, out.reason_code) == ("refusal", "NO_SUPPORT"), question


def test_two_initials_are_not_joined():
    from jurisengine.service.explain import _spaced
    assert _spaced("b.c. esa") == "b c esa" and _spaced("e.s.a.") == "esa"


def test_chapters_are_the_corpus_headers_chapters():
    import re as _re
    from jurisengine.service.explain import CHAPTERS
    found = {}
    for path in (ROOT / "data" / "corpus").glob("*.txt"):
        head = dict(line[1:].split(" ", 1) for line in path.read_text(encoding="utf-8").splitlines()[:12]
                    if line.startswith("@") and " " in line)
        chapter = _re.search(r"\bc\. ([A-Z]?-?\d+(?:\.\d+)?)", head.get("title", ""))  # NB: "c. E-7.2"
        if chapter:
            found[head["instrument"]] = chapter.group(1).lower()
    assert found == CHAPTERS


def test_a_decimal_chapter_is_read_whole():
    """Verifier pass 1 on #204: "c. E-7.2" was read as "e-7", so New Brunswick's own chapter
    would have counted as another chapter."""
    from jurisengine.service.explain import _names_another_chapter
    act = "employment standards act snb 1982 c. e-7.2"
    assert not _names_another_chapter(act, "nb-esa-1982:s9")
    assert _names_another_chapter(act, "ab-esc-2000:s21")
    assert not _names_another_chapter("employment standards code rsa 2000 c. e-9", "ab-esc-2000:s21")
    # delta check on #204: a section number after the chapter is not a decimal part of it
    assert not _names_another_chapter("employment standards code rsa 2000, c. e-9, 2(1)", "ab-esc-2000:s21")
    assert not _names_another_chapter("employment standards code rsa 2000 c e-9 (2)", "ab-esc-2000:s21")
