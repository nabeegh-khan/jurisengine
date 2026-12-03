"""check_corpus (DESIGN section 4, check 7): stored provisions against the section lists."""
from datetime import date
from pathlib import Path

import pytest

from jurisengine.checks.__main__ import main
from jurisengine.checks.corpus import check_corpus
from jurisengine.checks.section_lists import SectionList, read_section_lists
from jurisengine.snapshot import build_snapshot

ROOT = Path(__file__).resolve().parents[1]
CORPUS = ROOT / "data" / "corpus"
SECTIONS = CORPUS / "sections"
DAY = date(2026, 1, 1)


def row(pid, number, level="subsection", parent=None, heading="Overtime", in_force=DAY, inst="on-act"):
    return {"id": pid, "instrument_id": inst, "jurisdiction": "CA-ON", "parent_id": parent,
            "level": level, "number": number, "heading": heading, "in_force_from": in_force,
            "in_force_to": None}


def snapshot(*extra, instruments=None):
    sections = [row("on-act:s1", "1", level="section"),
                row("on-act:s1(1)", "1", parent="on-act:s1"),
                row("on-act:s1(1)(a)", "a", level="clause", parent="on-act:s1(1)"),
                row("on-act:s2", "2", level="section")]
    return {"instrument": instruments or [{"id": "on-act", "ingest_status": "ingested"}],
            "section": sections + list(extra)}


def lists(numbers=("1", "2"), excluded=None, commencements=(), inst="on-act"):
    return {inst: SectionList(list(numbers), dict(excluded or {}), list(commencements))}


def test_a_clean_snapshot_passes():
    assert check_corpus(snapshot(), lists(commencements=["on-act:s1(1)"])) == []


def test_a_stored_section_not_in_the_list_fails():
    assert check_corpus(snapshot(), lists(numbers=["1"])) == [
        "instrument on-act: section 2 is stored but not in the section list"]


def test_a_listed_section_not_stored_fails():
    assert check_corpus(snapshot(), lists(numbers=["1", "2", "2.1"])) == [
        "instrument on-act: section 2.1 is listed but not stored"]


def test_a_listed_number_that_is_also_excluded_fails():
    problems = check_corpus(snapshot(), lists(excluded={"2": "repealed"}))
    assert "instrument on-act: section 2 is both listed and excluded" in problems


def test_an_excluded_number_that_is_stored_fails():
    assert sorted(check_corpus(snapshot(), lists(numbers=["1"], excluded={"2": "repealed"}))) == [
        "instrument on-act: excluded section 2 is stored",
        "instrument on-act: section 2 is stored but not in the section list"]


def test_an_excluded_number_that_is_not_stored_passes():
    assert check_corpus(snapshot(), lists(excluded={"47.1": "not in force"})) == []


def test_a_commencement_provision_not_stored_fails():
    assert check_corpus(snapshot(), lists(commencements=["on-act:s1(2)"])) == [
        "instrument on-act: commencement provision on-act:s1(2) is not stored"]


@pytest.mark.parametrize("heading", [None, "", "  "])
def test_a_row_with_no_heading_fails(heading):
    extra = row("on-act:s1(2)", "2", parent="on-act:s1", heading=heading)
    assert check_corpus(snapshot(extra), lists()) == ["section on-act:s1(2): no heading"]


def test_a_row_with_no_in_force_date_fails():
    extra = row("on-act:s1(2)", "2", parent="on-act:s1", in_force=None)
    assert check_corpus(snapshot(extra), lists()) == ["section on-act:s1(2): no in_force_from"]


def test_a_row_whose_parent_is_not_stored_fails():
    extra = row("on-act:s3(1)", "1", parent="on-act:s3")
    assert check_corpus(snapshot(extra), lists()) == [
        "section on-act:s3(1): parent on-act:s3 is not a stored provision of on-act"]


def test_a_row_whose_parent_belongs_to_another_instrument_fails():
    other = row("bc-act:s1", "1", level="section", inst="bc-act")
    extra = row("on-act:s9(1)", "1", parent="bc-act:s1")
    instruments = [{"id": "on-act", "ingest_status": "ingested"},
                   {"id": "bc-act", "ingest_status": "ingested"}]
    problems = check_corpus(snapshot(other, extra, instruments=instruments),
                            lists() | lists(numbers=["1"], inst="bc-act"))
    assert problems == ["section on-act:s9(1): parent bc-act:s1 is not a stored provision of on-act"]


def test_a_row_with_no_parent_below_section_level_fails():
    extra = row("on-act:s1(2)", "2", parent=None)
    assert check_corpus(snapshot(extra), lists()) == [
        "section on-act:s1(2): parent None is not a stored provision of on-act"]


def test_a_row_whose_id_is_not_its_parent_and_number_fails():
    extra = row("on-act:s1(3)", "2", parent="on-act:s1")
    assert check_corpus(snapshot(extra), lists()) == [
        "section on-act:s1(3): id is not on-act:s1(2)"]


def test_an_ingested_instrument_with_no_list_fails():
    instruments = [{"id": "on-act", "ingest_status": "ingested"},
                   {"id": "bc-act", "ingest_status": "ingested"}]
    assert check_corpus(snapshot(instruments=instruments), lists()) == [
        "instrument bc-act: ingested but has no section list"]


@pytest.mark.parametrize("instruments", [[{"id": "qc-act", "ingest_status": "not_licensed"}], []])
def test_a_list_for_an_instrument_that_is_not_ingested_fails(instruments):
    instruments = [{"id": "on-act", "ingest_status": "ingested"}] + instruments
    assert check_corpus(snapshot(instruments=instruments), lists() | lists(inst="qc-act")) == [
        "section list qc-act: instrument is not ingested"]


def test_the_list_file_format_is_read(tmp_path):
    (tmp_path / "on-act.txt").write_text(
        "# comment\n\n1\n2\nexclude 47.1 not in force (proclamation)\n"
        "commencement on-act:s1(1)\n", encoding="utf-8")
    assert read_section_lists(tmp_path) == {
        "on-act": SectionList(["1", "2"], {"47.1": "not in force (proclamation)"}, ["on-act:s1(1)"])}


@pytest.mark.parametrize("line", ["exclude 47.1", "commencement", "1 2", "include 3"])
def test_a_malformed_list_line_is_an_input_error(tmp_path, line):
    (tmp_path / "on-act.txt").write_text(f"1\n{line}\n", encoding="utf-8")
    with pytest.raises(ValueError, match="on-act.txt line 2"):
        read_section_lists(tmp_path)


# The repository's own data: the fixtures as the CLI parses them in seed mode, and the lists.

@pytest.fixture(scope="module")
def real():
    return build_snapshot(CORPUS, ROOT / "data" / "seed"), read_section_lists(SECTIONS)


def test_the_repository_corpus_passes(real):
    snap, section_lists = real
    assert check_corpus(snap, section_lists) == []


def test_the_lists_hold_the_audited_section_counts(real):
    _, section_lists = real
    counts = {inst: len(sl.numbers) for inst, sl in section_lists.items()}
    assert counts == {"on-esa-2000": 259, "bc-esa-1996": 154, "ca-clc-1985": 217, "ab-esc-2000": 191,
                      "nb-esa-1982": 131}  # New Brunswick: the HTML's 131 section ids (CORPUS.md section 6)


def test_the_cli_runs_check_corpus_on_the_repository(capsys):
    code = main(["--fixtures", str(CORPUS), "--seed", str(ROOT / "data" / "seed"),
                 "--locales", str(ROOT / "locales"), "--as-of", "2026-11-12"])
    out = capsys.readouterr().out.splitlines()
    assert "PASS check_corpus" in out and code == 0


def test_a_commencement_id_of_another_instrument_fails():
    other = row("bc-act:s1", "1", level="section", inst="bc-act")
    snap = snapshot(other, instruments=[{"id": "on-act", "ingest_status": "ingested"},
                                        {"id": "bc-act", "ingest_status": "ingested"}])
    section_lists = {**lists(commencements=["bc-act:s1"]), **lists(numbers=["1"], inst="bc-act")}
    assert any("bc-act:s1" in p for p in check_corpus(snap, section_lists))


def test_a_number_listed_twice_is_an_input_error(tmp_path):
    (tmp_path / "on-act.txt").write_text("1\n2\n1\n", encoding="utf-8")
    with pytest.raises(ValueError, match="twice"):
        read_section_lists(tmp_path)


def test_an_indented_comment_is_a_comment(tmp_path):
    (tmp_path / "on-act.txt").write_text("  # a note\n1\n", encoding="utf-8")
    assert read_section_lists(tmp_path)["on-act"].numbers == ["1"]


TRANSITION_TEXT = ("read immediately before", "read on december 31, 2017", "as it read before",
                   "the former act that has not been")
# Caught by the text rule but not transitional: a reprisal clause that names a section as it read
# before an amendment. Kept out of the list rather than listed under a wrong label.
NOT_TRANSITIONAL = {"on-esa-2000:s74.12(1)(a)"}


def test_every_transitional_provision_in_the_fixtures_is_listed():
    """Mechanical floor for the commencement lines (verifier of PR #110): every provision under a
    marginal note that says transition, and every provision whose text keeps an earlier version
    of a rule in force, is listed. Judgement may add others; it may not leave these out."""
    from jurisengine.parser.build import parse_fixture
    listed = {c for sl in read_section_lists(SECTIONS).values() for c in sl.commencements}
    required = set()
    for fixture in sorted(CORPUS.glob("*.txt")):
        for prov in parse_fixture(fixture.read_text(encoding="utf-8")).provisions:
            text = " ".join((prov.text or "").lower().split())
            if text.lstrip("[").startswith("repealed") or prov.id in NOT_TRANSITIONAL:
                continue  # a repealed stub states no rule
            if "transition" in (prov.heading or "").lower() or any(t in text for t in TRANSITION_TEXT):
                required.add(prov.id)
    assert sorted(required - listed) == []


@pytest.mark.parametrize("line", ["exclude 3 repealed", "commencement on-act:s1"])
def test_a_repeated_exclude_or_commencement_line_is_an_input_error(tmp_path, line):
    (tmp_path / "on-act.txt").write_text(f"1\n{line}\n{line}\n", encoding="utf-8")
    with pytest.raises(ValueError, match="twice"):
        read_section_lists(tmp_path)
