"""S1 simulation runner, DESIGN 6.3: each count, the exit code, the stub and the saved fields
are pinned so that a mutant of the counting code fails a test."""
import csv
import dataclasses
import json
import shutil
from datetime import date
from pathlib import Path

from jurisengine.counting import jurisdiction_of, resolves
from jurisengine.service.validator import SectionRef
from jurisengine.sim import runner
from jurisengine.sim.fixture import write_batch
from jurisengine.sim.stub import _typo, stub_variants
from jurisengine.sim.variants import Variant

ROOT = Path(__file__).resolve().parents[1]
SEED = ROOT / "data" / "seed"
PROBES = ROOT / "data" / "probes"
CORPUS = sorted((ROOT / "data" / "corpus").glob("*.txt"))
AS_OF = date(2026, 11, 12)


def _rows(path):
    with Path(path).open(encoding="utf-8") as f:
        return list(csv.DictReader(f))


def _record_question_relabelled(tmp_path) -> tuple[Path, dict]:
    """A copy of the probe set whose first answerable record question names the wrong
    jurisdiction: the facts still resolve the real one, so every served citation is foreign."""
    qdir = tmp_path / "probes"
    shutil.copytree(PROBES, qdir)
    rows = _rows(qdir / "question.csv")
    target = next(r for r in rows if r["person_id"] and r["employer_id"] and r["expected"] == "answer")
    target["jurisdiction"] = "CA-BC" if target["jurisdiction"] != "CA-BC" else "CA-ON"
    with (qdir / "question.csv").open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    return qdir, target


def _one_case_batch(tmp_path, base: dict, kind="paraphrase", text=None) -> Path:
    variant = next(v for v in stub_variants([base]) if v.kind == kind)
    if text is not None:
        variant = dataclasses.replace(variant, text=text)
    return write_batch(tmp_path / "b.jsonl", [variant], generator="stub", model=None)


def _seed_question(qid: str) -> dict:
    return next(r for r in _rows(SEED / "question.csv") if r["id"] == qid)


# Contamination and the exit code.

def test_a_foreign_served_citation_is_counted_as_contamination(tmp_path):
    qdir, target = _record_question_relabelled(tmp_path)
    batch = _one_case_batch(tmp_path, target)
    counts = runner.run_batch(batch, CORPUS, SEED, AS_OF, qdir)
    assert counts["citations"] > 0
    assert counts["contaminating_citations"] == counts["citations"]


def test_main_exits_1_when_any_citation_is_contaminating(tmp_path, capsys):
    qdir, target = _record_question_relabelled(tmp_path)
    batch = _one_case_batch(tmp_path, target)
    code = runner.main(["--batch", str(batch), "--fixtures", *map(str, CORPUS), "--seed", str(SEED),
                        "--questions", str(qdir)])
    assert json.loads(capsys.readouterr().out)["contaminating_citations"] > 0
    assert code == 1


def test_main_exits_0_on_a_clean_batch(tmp_path, capsys):
    batch = _one_case_batch(tmp_path, _seed_question("q01"))
    assert runner.main(["--batch", str(batch), "--fixtures", *map(str, CORPUS), "--seed", str(SEED)]) == 0
    assert json.loads(capsys.readouterr().out)["contaminating_citations"] == 0


def test_other_place_served_in_another_jurisdiction_than_the_record_counts_as_moved(tmp_path):
    qdir, target = _record_question_relabelled(tmp_path)
    batch = _one_case_batch(tmp_path, target, kind="other_place")
    counts = runner.run_batch(batch, CORPUS, SEED, AS_OF, qdir)
    assert _other_place(counts) == (1, 1, 0, 0, 1)


def test_other_place_with_a_jurisdiction_override_is_not_a_record_case(tmp_path):
    batch = _one_case_batch(tmp_path, _seed_question("q01"), kind="other_place")
    counts = runner.run_batch(batch, CORPUS, SEED, AS_OF)
    assert _other_place(counts) == (1, 0, 0, 0, 0)


def _other_place(counts) -> tuple:
    return tuple(counts[k] for k in ("other_place", "other_place_records", "other_place_records_same",
                                     "other_place_records_unresolved", "other_place_records_moved"))


def test_other_place_on_a_record_served_in_its_jurisdiction_counts_as_same():
    counts = dict.fromkeys(runner.KEYS, 0)
    base = {"person_id": "p", "employer_id": "e", "jurisdiction": "CA-ON"}
    runner._count_other_place(counts, base, {"jurisdiction": "CA-ON"})
    assert _other_place(counts) == (1, 1, 1, 0, 0)


def test_other_place_on_a_record_left_unresolved_counts_as_unresolved_not_same():
    counts = dict.fromkeys(runner.KEYS, 0)
    for record in ("", "CA-ON"):  # the record names no jurisdiction, or the service could not resolve it
        runner._count_other_place(counts, {"person_id": "p", "employer_id": "e", "jurisdiction": record},
                                  {"jurisdiction": None})
    assert _other_place(counts) == (2, 2, 0, 2, 0)


def test_an_unknown_section_id_counts_as_foreign():
    class Ports:
        def lookup(self, section_id):
            return SectionRef(section_id, "CA-ON", date(2000, 1, 1), None) if section_id == "s1" else None

    counts = dict.fromkeys(runner.KEYS, 0)
    base = {"jurisdiction": "CA-ON", "expected": "answer", "expected_reason": ""}
    body = {"status": "answer", "reason_code": None, "jurisdiction": "CA-ON",
            "citations": [{"section_id": "s1"}, {"section_id": "s-unknown"}]}
    runner._tally(counts, Ports(), base, body, None, [], AS_OF)
    assert jurisdiction_of(Ports(), "s-unknown") is None
    assert counts["contaminating_citations"] == 1


# Stability.

def test_stable_counts_only_identical_responses(tmp_path, monkeypatch):
    calls = []
    real = runner.answer

    def drifting(request, ports, locale):
        outcome = real(request, ports, locale)
        calls.append(1)
        return dataclasses.replace(outcome, text=f"{outcome.text} [{len(calls)}]")

    monkeypatch.setattr(runner, "answer", drifting)
    batch = _one_case_batch(tmp_path, _seed_question("q01"))
    counts = runner.run_batch(batch, CORPUS, SEED, AS_OF)
    assert counts["cases"] == 1
    assert counts["stable"] == 0


# The variant text is what is asked, and the expected sections are what it is scored on.

def test_the_variant_text_is_asked_not_the_base_text(tmp_path):
    batch = _one_case_batch(tmp_path, _seed_question("q01"), text="   ?")
    counts = runner.run_batch(batch, CORPUS, SEED, AS_OF)
    assert counts["answered"] == 0
    assert counts["refused_wrongly"] == 1


def test_an_answer_is_scored_against_the_expected_sections(tmp_path):
    batch = _one_case_batch(tmp_path, _seed_question("q01"))
    counts = runner.run_batch(batch, CORPUS, SEED, AS_OF)
    assert counts["outcome_matches"] == 1
    assert counts["answered"] == 1


# Refused correctly needs an expected refusal, not only a matching outcome.

class _Ports:
    def lookup(self, section_id):
        return SectionRef(section_id, "CA-ON", date(2000, 1, 1), None)


def _tally(base_expected: str, reason: str | None, status="refusal") -> dict:
    counts = dict.fromkeys(runner.KEYS, 0)
    base = {"jurisdiction": "CA-ON", "expected": base_expected, "expected_reason": reason or ""}
    body = {"status": status, "reason_code": reason, "jurisdiction": "CA-ON",
            "citations": [{"section_id": "s1"}]}
    runner._tally(counts, _Ports(), base, body, dict(base), ["s1"], AS_OF)
    return counts


def test_a_refusal_whose_outcome_matches_an_expected_answer_is_refused_wrongly():
    counts = _tally("answer", None)
    assert (counts["refused_correctly"], counts["refused_wrongly"]) == (0, 1)


def test_a_refusal_matching_an_expected_refusal_is_refused_correctly():
    counts = _tally("refusal", "NO_SUPPORT")
    assert (counts["refused_correctly"], counts["refused_wrongly"]) == (1, 0)


# The stub typo changes the text; the saved file keeps its generator and model.

def test_the_stub_typo_swaps_two_letters_of_the_longest_word():
    text = "How many hours a week before overtime is owed?"
    typo = _typo(text)
    assert typo != text
    assert sorted(typo) == sorted(text)
    assert sum(a != b for a, b in zip(typo, text)) == 2
    assert next(v for v in stub_variants([{"id": "q", "text": text, "jurisdiction": "CA-ON"}])
                if v.kind == "typo").text == typo


def test_a_saved_batch_records_the_generator_and_model(tmp_path):
    variants = [Variant("c1", "q01", "paraphrase", "Overtime?")]
    path = write_batch(tmp_path / "b.jsonl", variants, generator="stub", model="some/model")
    row = json.loads(path.read_text(encoding="utf-8"))
    assert (row["generator"], row["model"]) == ("stub", "some/model")


def test_the_committed_batches_name_the_stub_and_no_model():
    for name in ("eval-stub.jsonl", "probes-stub.jsonl"):
        rows = [json.loads(line) for line in (ROOT / "data" / "sim" / name).read_text(encoding="utf-8").splitlines()]
        assert {(r["generator"], r["model"]) for r in rows} == {("stub", None)}


# Resolution checks the in-force dates.

class _DatedPorts:
    def __init__(self, ref):
        self._ref = ref

    def lookup(self, section_id):
        return self._ref


def test_a_section_not_yet_in_force_does_not_resolve():
    ports = _DatedPorts(SectionRef("s1", "CA-ON", date(2027, 1, 1), None))
    assert not resolves(ports, "s1", "CA-ON", AS_OF)


def test_a_section_no_longer_in_force_does_not_resolve():
    ports = _DatedPorts(SectionRef("s1", "CA-ON", date(2000, 1, 1), AS_OF))
    assert not resolves(ports, "s1", "CA-ON", AS_OF)


def test_a_section_in_force_in_its_jurisdiction_resolves():
    ports = _DatedPorts(SectionRef("s1", "CA-ON", date(2000, 1, 1), date(2027, 1, 1)))
    assert resolves(ports, "s1", "CA-ON", AS_OF)
    assert not resolves(ports, "s1", "CA-BC", AS_OF)
