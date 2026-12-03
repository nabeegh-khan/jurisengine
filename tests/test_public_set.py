"""DESIGN 6.7: the public question set. Our wording, on topics from official guides; expected outcome
derived from the seed's topic cells, never typed per question."""
import csv
import re
from pathlib import Path
from urllib.parse import urlparse

import pytest

from jurisengine.harness import public_set

ROOT = Path(__file__).resolve().parents[1]
PUBLIC = ROOT / "data" / "public"
SOURCES = ROOT / "data" / "public_sources"
DOMAINS = {"CA-ON": "www.ontario.ca", "CA-BC": "www.bclaws.gov.bc.ca", "CA-AB": "www.alberta.ca", "CA": "www.canada.ca"}
ACT_DOMAINS = {"CA-ON": "www.ontario.ca", "CA-BC": "www.bclaws.gov.bc.ca", "CA-AB": "kings-printer.alberta.ca",
               "CA": "laws-lois.justice.gc.ca"}


def rows(name):
    with (PUBLIC / name).open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def test_the_derived_files_are_exactly_what_the_source_list_gives(tmp_path):
    public_set.write(public_set.derive(public_set.read_source(SOURCES), ROOT / "data" / "seed"), tmp_path)
    for name in ("question.csv", "question_section.csv", "question_scope.csv"):
        assert (tmp_path / name).read_text(encoding="utf-8") == (PUBLIC / name).read_text(encoding="utf-8"), name
    assert (tmp_path / "question_source.csv").read_text(encoding="utf-8") ==         (SOURCES / "question_source.csv").read_text(encoding="utf-8")


def test_every_question_has_an_official_source_on_its_own_jurisdiction_s_site():
    source = public_set.read_source(SOURCES)
    assert source and len({r["id"] for r in source}) == len(source)
    assert len({(r["jurisdiction"], r["text"].casefold()) for r in source}) == len(source)
    paired = [r for r in source if r["jurisdiction"] != "CA-QC"]
    texts = {r["text"] for r in paired}
    # paired: each wording in all four loaded jurisdictions, except one Ontario-only wording (DESIGN 6.7)
    assert sum(sum(r["text"] == t for r in paired) != 4 for t in texts) == 1
    for r in source:
        out = r["topic"] == "out_of_scope"
        assert r["kind"] == ("own_words_act" if out or r["jurisdiction"] == "CA-QC" else "own_words"), r["id"]
        if r["jurisdiction"] == "CA-QC":
            continue  # checked below
        assert urlparse(r["url"]).netloc == (ACT_DOMAINS if out else DOMAINS)[r["jurisdiction"]], r["id"]
        assert re.fullmatch(r"2026-11-\d\d", r["read_date"])
        assert r["topic"] in public_set.TOPICS


@pytest.mark.parametrize("jurisdiction, topic, expected, reason, sections", [
    ("CA-ON", "overtime_weekly", "answer", "", {"on-esa-2000:s22(1)"}),
    ("CA-ON", "overtime_daily", "answer", "", {"on-esa-2000:s22(1)"}),       # not_applicable, weekly sibling (5.6)
    ("CA-BC", "severance_pay", "answer", "", {"bc-esa-1996:s63(1)", "bc-esa-1996:s63(2)", "bc-esa-1996:s63(3)"}),
    ("CA", "vacation", "answer", "", {"ca-clc-1985:s184"}),
    ("CA-AB", "severance_pay", "answer", "", {"ab-esc-2000:s56", "ab-esc-2000:s57(1)"}),  # termination sibling
    ("CA-AB", "out_of_scope", "refusal", "NO_SUPPORT", set()),
    ("CA-QC", "vacation", "refusal", "NOT_COVERED", set()),  # Act not licensed, nothing loaded (D8)
])
def test_the_expected_outcome_comes_from_the_seed_cells(jurisdiction, topic, expected, reason, sections):
    row = {"id": "x1", "jurisdiction": jurisdiction, "topic": topic, "text": "t", "url": "u", "read_date": "2026-11-14",
           "kind": "own_words"}
    derived = public_set.derive([row], ROOT / "data" / "seed")
    [q] = derived["question"]
    assert (q["expected"], q["expected_reason"]) == (expected, reason)
    assert {s["section_id"] for s in derived["question_section"]} == sections


def test_each_wording_is_one_probe_pair_across_the_four_jurisdictions():
    pairs = {}
    for q in rows("question.csv"):
        pairs.setdefault(q["probe_pair"], []).append(q)
    pairs.pop("", None)  # unpaired rows: the Ontario-only wording and the Quebec rows
    assert len(pairs) == 61  # 55 + 3 new answer wordings + 3 new out-of-scope wordings
    assert all(len(qs) == 4 and len({q["text"] for q in qs}) == 1
               and {q["jurisdiction"] for q in qs} == {"CA-ON", "CA-BC", "CA-AB", "CA"} for qs in pairs.values())


def test_the_harness_hard_gates_pass_on_the_set(tmp_path, capsys):
    from jurisengine.harness.__main__ import main as harness
    from jurisengine.service.cli import main as cli
    run = tmp_path / "run.jsonl"
    assert cli(["run", "--fixtures", str(ROOT / "data" / "corpus"), "--seed", str(ROOT / "data" / "seed"),
                "--questions", str(PUBLIC), "--as-of", "2026-11-12", "--out", str(run)]) == 0
    harness(["--run", str(run), "--fixtures", str(ROOT / "data" / "corpus"), "--seed", str(ROOT / "data" / "seed"),
             "--questions", str(PUBLIC)])
    out = capsys.readouterr().out
    assert "PASS run_completeness overall" in out
    assert "PASS citation_resolution overall" in out
    assert "PASS contamination overall: 0 (threshold 0, n=244)" in out
    # EVAL's numbers, pinned (verifier pass 1): a change to them fails here first
    assert ("INFO outcomes overall: answered_correctly=177 refused_correctly=64 refused_wrongly=16 "
            "answered_wrongly=0 (n=257)") in out


def test_a_not_applicable_cell_with_no_confirmed_sibling_expects_not_applicable(tmp_path):
    seed = tmp_path / "seed"
    import shutil
    shutil.copytree(ROOT / "data" / "seed", seed)
    shutil.copytree(ROOT / "data" / "topic_rules", tmp_path / "topic_rules")
    cells = (seed / "topic_cell.csv").read_text(encoding="utf-8").replace(
        "termination_notice,CA-BC,confirmed", "termination_notice,CA-BC,not_applicable")
    (seed / "topic_cell.csv").write_text(cells, encoding="utf-8")
    row = {"id": "x1", "jurisdiction": "CA-BC", "topic": "severance_pay", "text": "t", "url": "u",
           "read_date": "2026-11-14", "kind": "own_words"}
    [q] = public_set.derive([row], seed)["question"]
    assert (q["expected"], q["expected_reason"]) == ("refusal", "NOT_APPLICABLE")


def test_a_topic_with_no_cell_stops_the_derivation():
    row = {"id": "x1", "jurisdiction": "CA-NU", "topic": "vacation", "text": "t", "url": "u",
           "read_date": "2026-11-14", "kind": "own_words"}
    with pytest.raises(ValueError, match="no cell for vacation in CA-NU"):
        public_set.derive([row], ROOT / "data" / "seed")


def test_b_public_is_257_questions_with_193_tier_1():
    questions = rows("question.csv")
    assert len(questions) == 257
    assert sum(q["tier"] == "1" for q in questions) == 193


def test_tier_follows_the_expected_outcome():
    for q in rows("question.csv"):
        assert q["tier"] == ("1" if q["expected"] == "answer" else "2"), q["id"]


def test_a_quebec_question_expects_not_covered_and_records_the_instrument_source():
    quebec = [q for q in rows("question.csv") if q["jurisdiction"] == "CA-QC"]
    assert len(quebec) == 12
    assert all((q["expected"], q["expected_reason"]) == ("refusal", "NOT_COVERED") for q in quebec)
    sources = {s["question_id"]: s for s in rows_sources()}
    assert all(urlparse(sources[q["id"]]["url"]).netloc == "www.legisquebec.gouv.qc.ca" for q in quebec)


def rows_sources():
    with (SOURCES / "question_source.csv").open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def test_a_not_licensed_instrument_does_not_hide_a_loaded_statute(tmp_path):
    # verifier pass 1 on #163: an unlicensed regulation in a loaded jurisdiction must not refuse it
    import shutil
    seed = tmp_path / "seed"
    shutil.copytree(ROOT / "data" / "seed", seed)
    shutil.copytree(ROOT / "data" / "topic_rules", tmp_path / "topic_rules")
    shutil.copytree(ROOT / "data" / "corpus", tmp_path / "corpus")
    with (seed / "instrument.csv").open("a", encoding="utf-8") as f:
        f.write("on-reg-x,CA-ON,An Ontario regulation,O. Reg. X,regulation,2026-11-01,https://www.ontario.ca/laws/regulation/x,"
                "Not licensed,not_licensed,2026-11-14,none,,,\n")
    row = {"id": "x1", "jurisdiction": "CA-ON", "topic": "vacation", "text": "t", "url": "u",
           "read_date": "2026-11-14", "kind": "own_words"}
    [q] = public_set.derive([row], seed)["question"]
    assert q["expected"] == "answer"


def test_the_quebec_reference_is_the_instrument_s_recorded_source_url():
    with (ROOT / "data" / "seed" / "instrument.csv").open(encoding="utf-8", newline="") as f:
        url = next(r["source_url"] for r in csv.DictReader(f) if r["jurisdiction"] == "CA-QC")
    sources = {s["question_id"]: s for s in rows_sources()}
    assert {sources[q["id"]]["url"] for q in rows("question.csv") if q["jurisdiction"] == "CA-QC"} == {url}
    with (ROOT / "data" / "seed" / "instrument.csv").open(encoding="utf-8", newline="") as f:
        read = next(r["read_date"] for r in csv.DictReader(f) if r["jurisdiction"] == "CA-QC")
    # no page was read for these rows: their date is the instrument's own read date (verifier pass 2, #163)
    assert {sources[q["id"]]["read_date"] for q in rows("question.csv") if q["jurisdiction"] == "CA-QC"} == {read}


def test_the_ontario_only_wording_is_asked_in_ontario_only():
    source = public_set.read_source(SOURCES)
    single = [r for r in source if r["jurisdiction"] != "CA-QC"
              and sum(x["text"] == r["text"] for x in source if x["jurisdiction"] != "CA-QC") == 1]
    assert [r["jurisdiction"] for r in single] == ["CA-ON"]
