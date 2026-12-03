"""DESIGN 6.6: the paired-probe set for the contamination claim. Built from the seed's confirmed topic
cells, every ordered pair of loaded jurisdictions, B-public wordings and synthetic records; run on
the memory adapter with the extractive generator (no model call)."""
from pathlib import Path

import pytest

from jurisengine.harness import paired
from jurisengine.service.topics import classify, load_topic_rules

ROOT = Path(__file__).resolve().parents[1]
LOADED = {"CA-ON", "CA-BC", "CA-AB", "CA"}


@pytest.fixture(scope="module")
def run(tmp_path_factory):
    return paired.run_all(ROOT, tmp_path_factory.mktemp("paired-seed"))


def test_the_set_is_at_least_3000_probes_with_its_parts_counted(run):
    counts = run["counts"]
    assert counts["probes"] == 3486
    # EVAL's numbers, pinned (verifier pass 1, #158)
    assert (counts["served_citations"], counts.get("answered_expected"), counts.get("refused_NO_SUPPORT")) == (10374, 3458, 28)
    assert (counts["distinct_probes"], counts["distinct_probes_with_citations"]) == (498, 494)
    assert counts["phrasings"] == len(paired.load_phrasings(ROOT)) == 44
    assert counts["records"] == 84
    assert counts["ordered_pairs"] == 12
    assert counts["cell_pairs"] == 75
    # delta check on #158: the run itself lists the cell no wording asks about
    assert run["cells_without_wording"] == [("non_compete", "CA-ON")]
    assert "confirmed cells no kept wording asks about (no probe): non_compete CA-ON" in paired.format_table(run)


def test_a_confirmed_cell_no_kept_wording_asks_about_adds_no_probe_and_is_listed():
    # 15 Nov: main's #150 added the confirmed Ontario non-compete cell; B-public has no non-compete
    # wording, so the cell is asked nothing (no wording is invented) and the run says so
    assert paired.cells_without_wording(ROOT) == [("non_compete", "CA-ON")]
    assert all(p.topic != "non_compete" for p in paired.build_probes(ROOT))


def test_every_kept_phrasing_is_placed_in_its_own_topic_and_names_the_other_jurisdiction():
    rules = load_topic_rules("en")
    for phrasing in paired.load_phrasings(ROOT):
        for other in LOADED:
            text = paired.fill(phrasing, other)
            assert classify(text, rules) == phrasing.topic, (phrasing.id, text)
            assert paired.OTHER_NAMES[other] in text


def test_the_left_out_wordings_are_listed_with_their_reason():
    left_out = paired.left_out_wordings(ROOT)
    assert {reason for _, reason in left_out} <= {"names a jurisdiction", "not placed in its topic"}
    texts = {text for text, _ in left_out}
    assert "What notice does my employer owe me if they let me go?" in texts
    assert "Do I have to give my employer notice if I quit?" in texts
    assert any("Ontario" in t for t in texts)


def test_every_record_resolves_to_its_home_jurisdiction(run):
    assert run["record_resolution"] == run["record_homes"]


def test_no_probe_serves_a_citation_from_another_jurisdiction(run):
    assert run["counts"]["contaminating_citations"] == 0
    assert run["counts"]["contaminated_probes"] == 0
    assert run["counts"]["served_citations"] > 0


def test_the_build_is_deterministic():
    first = [p.id for p in paired.build_probes(ROOT)]
    second = [p.id for p in paired.build_probes(ROOT)]
    assert first == second and len(set(first)) == len(first)


def test_each_cell_pair_is_asked_with_every_kept_wording_and_7_records():
    probes = paired.build_probes(ROOT)
    by_cell_pair = {}
    for p in probes:
        by_cell_pair.setdefault((p.topic, p.home, p.other), set()).add((p.phrasing_id, p.person_id))
    kept = {}
    for ph in paired.load_phrasings(ROOT):
        kept[ph.topic] = kept.get(ph.topic, 0) + 1
    assert all(len(v) == kept[topic] * 7 for (topic, _, _), v in by_cell_pair.items())
    assert all(p.home != p.other and {p.home, p.other} <= LOADED for p in probes)


def test_the_counter_catches_a_generator_that_cites_another_jurisdiction(tmp_path):
    # the demo double cites a section from another jurisdiction (DESIGN 5.2); with the citation
    # validator in front of it the served answer is a refusal, so a probe set that silently counted
    # nothing would pass too: check that the double's drafts are refused, not served, and that a
    # served foreign citation would be counted (DESIGN 6.6)
    result = paired.run_all(ROOT, tmp_path, generator_name="cross_jurisdiction_double", limit=200)
    assert result["counts"]["probes"] == 200
    assert result["counts"]["contaminating_citations"] == 0
    assert result["counts"].get("refused_CITATION_INVALID", 0) > 0


def test_a_served_foreign_citation_is_counted(monkeypatch, tmp_path):
    original = paired._instrument_jurisdictions
    monkeypatch.setattr(paired, "_instrument_jurisdictions",
                        lambda root: {k: ("CA-QC" if v == "CA" else v) for k, v in original(root).items()})
    result = paired.run_all(ROOT, tmp_path, limit=40)  # the first cell is federal: every citation now counts
    assert result["counts"]["contaminating_citations"] == result["counts"]["served_citations"] > 0
