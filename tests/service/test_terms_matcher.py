"""Term pair matcher (DESIGN 5.13): folded whole words, consecutive, a final s dropped."""
import unicodedata

from jurisengine.service.terms import TermPair, load_term_pairs, match_pairs, pair_topic

OVERTIME = TermPair("ca-overtime", "CA", "ca-clc-1985", "ca-clc-1985:s166", "CLC, s. 166", "overtime",
                    "heures supplémentaires", "fr", "overtime_weekly", "https://example.org/166", "2026-11-12")
HOLIDAY = TermPair("ca-general-holiday", "CA", "ca-clc-1985", "ca-clc-1985:s166", "CLC, s. 166",
                   "general holiday", "jours fériés", "fr", "public_holidays", "https://example.org/166", "2026-11-12")
ONTARIO = TermPair("on-test", "CA-ON", "on-esa-2000", "on-esa-2000:s1(1)", "ESA 2000, s. 1(1)", "overtime",
                   "heures supplémentaires", "fr", "overtime_weekly", "https://example.org/on", "2026-11-12")
PAIRS = (OVERTIME, HOLIDAY, ONTARIO)


def ids(question: str, jurisdiction: str = "CA") -> list[str]:
    return [p.id for p in match_pairs(question, PAIRS, jurisdiction)]


def test_plural_and_singular_both_match():
    assert ids("Ai-je droit aux jours fériés ?") == ["ca-general-holiday"]
    assert ids("Un jour férié est-il payé ?") == ["ca-general-holiday"]


def test_composed_decomposed_and_stripped_accents_and_upper_case_match():
    composed = unicodedata.normalize("NFC", "jours fériés")
    decomposed = unicodedata.normalize("NFD", "jours fériés")
    assert composed != decomposed
    for wording in (composed, decomposed, "jours feries", "JOURS FERIES", "JOURS FÉRIÉS"):
        assert ids(f"Payé pour les {wording} ?") == ["ca-general-holiday"], wording


def test_a_curly_apostrophe_before_the_term_still_matches():
    assert ids("Combien d’heures supplémentaires me doit-on ?") == ["ca-overtime"]
    assert ids("Combien d'heures supplémentaires me doit-on ?") == ["ca-overtime"]


def test_a_longer_word_containing_the_term_does_not_match():
    assert ids("Des heures supplémentairement payées ?") == []
    assert ids("Les journées fériées ?") == []


def test_the_words_must_be_consecutive():
    assert ids("Les heures de travail supplémentaires ?") == []


def test_a_pair_of_another_jurisdiction_is_not_returned():
    assert ids("Des heures supplémentaires ?", "CA") == ["ca-overtime"]
    assert ids("Des heures supplémentaires ?", "CA-ON") == ["on-test"]
    assert ids("Des heures supplémentaires ?", "CA-BC") == []


def test_pairs_of_one_topic_give_that_topic_and_two_topics_give_none():
    assert pair_topic([OVERTIME]) == "overtime_weekly"
    assert pair_topic([]) is None
    assert pair_topic([OVERTIME, HOLIDAY]) is None


def test_the_shipped_file_holds_the_three_federal_pairs_in_order():
    pairs = load_term_pairs()
    assert [(p.id, p.jurisdiction, p.term_en, p.term, p.topic) for p in pairs] == [
        ("ca-overtime", "CA", "overtime", "heures supplémentaires", "overtime_weekly"),
        ("ca-general-holiday", "CA", "general holiday", "jours fériés", "public_holidays"),
        ("ca-vacation-pay", "CA", "vacation pay", "indemnité de congé annuel", "vacation"),
    ]
    assert {(p.source_section, p.source_citation) for p in pairs} == {
        ("ca-clc-1985:s166", "CLC, s. 166"), ("ca-clc-1985:s183", "CLC, s. 183")}


def test_a_pair_with_an_empty_or_punctuation_only_french_term_matches_nothing():
    for blank in ("", " ", "-", "(...)"):
        pair = TermPair("ca-blank", "CA", "ca-clc-1985", "ca-clc-1985:s166", "CLC, s. 166", "overtime", blank,
                        "fr", "overtime_weekly", "https://example.org/166", "2026-11-12")
        assert match_pairs("Des heures supplémentaires ?", (pair,), "CA") == [], repr(blank)
