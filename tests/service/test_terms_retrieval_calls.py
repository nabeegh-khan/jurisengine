"""DESIGN 5.13 step 3 on the term path: retrieval and the out-of-force check both get the pair's
English term as the query and every one of its content words as `needed`."""
from dataclasses import dataclass, field
from datetime import date

from jurisengine.service.locale import load_locale
from jurisengine.service.memory_ports import MemoryPorts
from jurisengine.service.pipeline import Request, answer
from jurisengine.service.terms import TermPair
from test_pipeline import FakePorts

AS_OF = date(2026, 11, 12)
VACATION_PAY = TermPair("ca-vacation-pay", "CA", "ca-clc-1985", "ca-clc-1985:s183", "CLC, s. 183", "vacation pay",
                        "indemnité de congé annuel", "fr", "vacation", "https://example.org/183", "2026-11-12")
QUESTION = "Combien d'indemnité de congé annuel me doit-on ?"


@dataclass
class RecordingPorts(FakePorts):
    """No English topic; one federal pair; records every search call."""
    calls: list = field(default_factory=list)

    def term_pairs(self):
        return [VACATION_PAY]

    def retrieve(self, question, jurisdiction, as_of, needed=2):
        self.calls.append(("retrieve", question, needed))
        return []

    def exists_out_of_force(self, question, jurisdiction, as_of, needed=2):
        self.calls.append(("exists_out_of_force", question, needed))
        # out-of-force provisions match only the pair's query with both of its words needed
        return self.out_of_force and (question, needed) == ("vacation pay", 2)


def ask(ports):
    return answer(Request(QUESTION, None, None, "CA", AS_OF), ports, load_locale("en"))


def test_retrieve_and_the_out_of_force_check_get_the_pair_query_and_its_word_count():
    ports = RecordingPorts(topic=None, cells={("vacation", "CA"): "confirmed"})
    out = ask(ports)
    assert out.reason_code == "NO_SUPPORT"
    assert ports.calls == [("retrieve", "vacation pay", 2), ("exists_out_of_force", "vacation pay", 2)]


def test_not_in_force_is_returned_on_the_term_path_when_only_out_of_force_provisions_match():
    ports = RecordingPorts(topic=None, cells={("vacation", "CA"): "confirmed"}, out_of_force=True)
    out = ask(ports)
    assert (out.status, out.reason_code) == ("refusal", "NOT_IN_FORCE")


HEADER = """@instrument ca-test
@jurisdiction CA
@title Federal Test Act
@short_cite FTA
@kind statute
@consolidation_date 2026-11-09
@in_force_from 2026-01-01
@source_url https://example.org/ca
@licence test
@read_date 2026-11-12
@read_method test
@scope_rule federal_work
@scope_citation FTA, s. 3(1)
@scope_url https://example.org/ca#s3
# Vacation
"""


def memory_ports(tmp_path, provision: str) -> MemoryPorts:
    corpus, seed = tmp_path / "corpus", tmp_path / "seed"
    corpus.mkdir()
    seed.mkdir()
    (corpus / "ca-test.txt").write_text(HEADER + f"184 {provision}\n", encoding="utf-8")
    (seed / "topic_cell.csv").write_text("topic,jurisdiction,status\nvacation,CA,confirmed\n", encoding="utf-8")
    (seed / "topic_cell_section.csv").write_text("topic,jurisdiction,section_id\nvacation,CA,ca-test:s184\n",
                                                 encoding="utf-8")
    return MemoryPorts.from_files(sorted(corpus.glob("*.txt")), seed, "en")


def test_a_provision_with_one_word_of_a_two_word_term_is_not_support(tmp_path):
    ports = memory_ports(tmp_path, "Every employee is entitled to a vacation of two weeks.")
    out = ask(ports)
    assert (out.status, out.reason_code) == ("refusal", "NO_SUPPORT")


def test_a_provision_with_both_words_of_the_term_is_support(tmp_path):
    ports = memory_ports(tmp_path, "The employer shall pay vacation pay within fourteen days.")
    out = ask(ports)
    assert (out.status, out.reason_code) == ("answer", None)
    assert [c["section_id"] for c in out.citations] == ["ca-test:s184"]


def test_an_english_row_adds_no_translation_notice():  # DESIGN 5.18: the question is in the statute's language
    from dataclasses import replace
    from jurisengine.service.term_path import term_notice
    locale = {"notice.term_pair": "{term_fr} {term_en} {source}"}
    assert term_notice(locale, [VACATION_PAY]) != []
    assert term_notice(locale, [replace(VACATION_PAY, lang="en")]) == []
