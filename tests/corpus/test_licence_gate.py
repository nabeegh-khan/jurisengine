"""No committed corpus file holds text from a jurisdiction whose publisher's terms forbid storing it
(DESIGN D8, 6.13; docs/CORPUS.md).

The set is read from CORPUS.md, never typed here: a section 1 heading ending "not ingested" (Quebec,
Prince Edward Island, Nova Scotia), or a licence register row whose "Storable?" cell says no
(Manitoba, Saskatchewan, Newfoundland and Labrador, Northwest Territories, Nunavut, Nova Scotia)."""
from pathlib import Path

from jurisengine.harness.licence_set import licence_restricted, not_ingested_headings, register_not_storable

ROOT = Path(__file__).resolve().parents[2]
CORPUS = ROOT / "data" / "corpus"
CORPUS_MD = ROOT / "docs" / "CORPUS.md"


def header_jurisdiction(path):
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.startswith("@jurisdiction "):
            return line.split(" ", 1)[1].strip()
    return None


def test_corpus_md_names_the_not_ingested_jurisdictions():
    assert not_ingested_headings(CORPUS_MD.read_text(encoding="utf-8")) == {"CA-QC", "CA-PE", "CA-NS"}


def test_the_register_names_the_jurisdictions_whose_terms_forbid_storage():
    assert register_not_storable(CORPUS_MD.read_text(encoding="utf-8")) == {
        "CA-MB", "CA-SK", "CA-NL", "CA-NT", "CA-NU", "CA-NS"}


def test_the_licence_refusal_set_is_the_eight():
    assert licence_restricted(ROOT) == {"CA-QC", "CA-PE", "CA-NS", "CA-MB", "CA-SK", "CA-NL", "CA-NT", "CA-NU"}


def test_editing_a_register_row_moves_the_set():
    text = CORPUS_MD.read_text(encoding="utf-8")
    yukon = next(line for line in text.splitlines() if line.startswith("| Yukon (`CA-YT`) |"))
    cells = yukon.split(" | ")
    edited = text.replace(yukon, " | ".join(cells[:-1] + ["No, without permission. |"]))
    assert "CA-YT" in register_not_storable(edited)
    assert "CA-YT" not in register_not_storable(text)


def test_licence_restricted_reads_the_file_in_its_root(tmp_path):
    text = CORPUS_MD.read_text(encoding="utf-8")
    yukon = next(line for line in text.splitlines() if line.startswith("| Yukon (`CA-YT`) |"))
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs" / "CORPUS.md").write_text(text.replace(yukon, yukon.rsplit(" | ", 1)[0] + " | No. |"),
                                                  encoding="utf-8")
    assert licence_restricted(tmp_path) == licence_restricted(ROOT) | {"CA-YT"}


def test_a_bold_or_lower_case_no_counts_and_rows_outside_the_register_do_not():
    text = CORPUS_MD.read_text(encoding="utf-8")
    yukon = next(line for line in text.splitlines() if line.startswith("| Yukon (`CA-YT`) |"))
    bold = text.replace(yukon, yukon.rsplit(" | ", 1)[0] + " | **No**, without permission. |")
    assert "CA-YT" in register_not_storable(bold)
    lower = text.replace(yukon, yukon.rsplit(" | ", 1)[0] + " | no (non-commercial only). |")
    assert "CA-YT" in register_not_storable(lower)
    outside = text + "\n\n## 9. Another table\n\n| A | B | C |\n|---|---|---|\n| Yukon (`CA-YT`) | x | No |\n"
    assert "CA-YT" not in register_not_storable(outside)


def test_a_register_row_that_is_neither_yes_nor_no_is_an_error():
    import pytest
    text = CORPUS_MD.read_text(encoding="utf-8")
    yukon = next(line for line in text.splitlines() if line.startswith("| Yukon (`CA-YT`) |"))
    with pytest.raises(ValueError, match="CA-YT"):
        register_not_storable(text.replace(yukon, yukon.rsplit(" | ", 1)[0] + " | Maybe. |"))
    with pytest.raises(ValueError, match="CA-YT"):  # "No" only as a whole word
        register_not_storable(text.replace(yukon, yukon.rsplit(" | ", 1)[0] + " | Note: permission pending. |"))
    not_storable = text.replace(yukon, yukon.rsplit(" | ", 1)[0] + " | Not storable. |")
    assert "CA-YT" in register_not_storable(not_storable)


def test_no_corpus_file_belongs_to_a_restricted_jurisdiction():
    blocked = licence_restricted(ROOT)
    found = {p.name: header_jurisdiction(p) for p in CORPUS.glob("*.txt")}
    assert found, "no corpus files found"
    assert all(found.values()), "a corpus file has no @jurisdiction header"
    assert {name: j for name, j in found.items() if j in blocked} == {}
