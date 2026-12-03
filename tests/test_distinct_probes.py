"""DESIGN 6.9: at least 3,000 distinct paired probes (unique question text and home jurisdiction),
expected sections computed from the loaded law, and a negative control on the same set (jurisdiction
filter off, citation validator off) that must show contamination, or the gated zero proves nothing."""
from pathlib import Path

import pytest

from jurisengine.harness import distinct
from jurisengine.service.resolver import resolve
from jurisengine.service.topics import classify, load_topic_rules

ROOT = Path(__file__).resolve().parents[1]
LOADED = {"CA-ON", "CA-BC", "CA-AB", "CA"}


@pytest.fixture(scope="module")
def probes():
    return distinct.build_probes(ROOT)


@pytest.fixture(scope="module")
def both(tmp_path_factory):
    return distinct.run_both(ROOT, tmp_path_factory.mktemp("distinct-seed"))


def test_at_least_3000_distinct_question_texts_each_asked_once_per_home(probes):
    # verifier pass 1 on #198: a question is its text; the same text in several homes is one question, paired
    texts = {p.text for p in probes}
    assert len(texts) == 3672 and len(probes) == 9306
    assert len({(p.text, p.home) for p in probes}) == len(probes)
    assert distinct.texts_by_homes(probes) == {1: 540, 2: 630, 3: 2502}
    # verifier pass 2 on #198: the bar is 3,000 distinct *paired* questions (asked in two homes or more)
    assert len(distinct.paired_texts(probes)) == 3132 >= 3000
    assert len({p.frame_id for p in probes}) == 24
    assert len({(p.topic, p.home) for p in probes}) == 26
    assert len({(p.home, p.other) for p in probes}) == 12
    values = distinct.load_values(ROOT)
    assert set(values) == {f.topic for f in distinct.load_frames(ROOT)}
    assert all(len(v) == len(set(v)) for v in values.values())
    assert {t: len(v) for t, v in values.items()} == {**{t: 46 for t in values}, "public_holidays": 13,
                                                      "severance_pay": 36, "non_compete": 36}


def test_every_filled_frame_is_placed_in_its_own_topic_and_names_the_other_jurisdiction():
    rules = load_topic_rules("en")
    values = distinct.load_values(ROOT)
    for frame in distinct.load_frames(ROOT):
        for value in values[frame.topic]:
            for other in LOADED:
                text = distinct.fill(frame, value, other)
                assert classify(text, rules) == frame.topic, text
                assert distinct.OTHER_NAMES[other] in text
                assert "{v}" not in text


def test_expected_sections_are_in_force_in_the_home_corpus_and_differ_by_home(probes):
    expected = distinct.expected_sections(ROOT)
    owner = distinct.instrument_jurisdictions(ROOT)
    for (topic, home), sections in expected.items():
        assert sections, (topic, home)
        assert all(owner[s.split(":")[0]] == home for s in sections), (topic, home)
    homes_of_text: dict[str, set[str]] = {}
    for p in probes:
        homes_of_text.setdefault(p.text, set()).add(p.home)
    for p in probes:
        for other_home in homes_of_text[p.text] - {p.home}:
            assert not expected[(p.topic, p.home)] & expected[(p.topic, other_home)]
    assert max(len(h) for h in homes_of_text.values()) == 3  # asked in each home but O


def test_a_cell_section_the_corpus_does_not_hold_in_force_fails_the_build(monkeypatch):
    original = distinct._cell_rows
    monkeypatch.setattr(distinct, "_cell_rows",
                        lambda root: original(root) + [{"topic": "vacation", "jurisdiction": "CA-ON",
                                                        "section_id": "on-esa-2000:s999"}])
    with pytest.raises(ValueError, match="s999"):
        distinct.expected_sections(ROOT)


def test_every_kept_record_resolves_to_its_home_and_the_dropped_patterns_are_listed():
    kept, dropped = distinct.records(ROOT)
    assert sum(len(v) for v in kept.values()) + len(dropped) == 12 * 8
    for (home, other), recs in kept.items():
        assert recs, (home, other)
        for r in recs:
            assert resolve(distinct.facts_of(r), distinct.AS_OF).jurisdiction == home
    assert dropped  # BC temporary assignment makes some patterns unresolved (DESIGN 6.9)
    assert sorted((h, o, p) for h, o, p, _ in dropped) == [
        ("CA-AB", "CA-BC", "101"), ("CA-AB", "CA-BC", "111"), ("CA-ON", "CA", "101"), ("CA-ON", "CA", "111"),
        ("CA-ON", "CA-BC", "101"), ("CA-ON", "CA-BC", "111")]
    assert {r for _, _, _, r in dropped} == {"JURISDICTION_UNRESOLVED"}


def test_probes_rotate_through_the_kept_records_of_their_pair(probes):
    kept, _ = distinct.records(ROOT)
    for (home, other), recs in kept.items():
        used = {p.person_id for p in probes if (p.home, p.other) == (home, other)}
        assert used == {r.person_id for r in recs}


def test_the_build_is_deterministic(probes):
    again = distinct.build_probes(ROOT)
    assert [p.id for p in again] == [p.id for p in probes]
    assert len({p.id for p in probes}) == len(probes)


@pytest.mark.scale
def test_the_gated_row_serves_no_citation_from_another_jurisdiction(both):
    gated = both["gated"]["counts"]
    assert gated["probes"] == 9306 and gated["texts"] == 3672
    assert gated["served_citations"] > 0
    assert gated["answered_all_expected"] == gated["status_answer"] == gated["with_citations"] == 9306
    assert (gated["texts_with_citations"], gated["contaminated_texts"]) == (3672, 0)
    assert (gated["paired_texts_with_citations"], gated["contaminated_paired_texts"]) == (3132, 0)
    # EVAL's numbers, pinned from CI's report artifact (run 43987360473)
    assert (gated["served_citations"], gated["distinct_behaviours"]) == (27918, 232)
    assert gated["contaminating_citations"] == 0 and gated["contaminated_probes"] == 0
    assert both["gated"]["record_resolution_mismatches"] == []


@pytest.mark.scale
def test_the_negative_control_on_the_same_set_shows_contamination(both):
    control = both["control"]["counts"]
    assert control["probes"] == both["gated"]["counts"]["probes"]
    assert both["control"]["probe_ids"] == both["gated"]["probe_ids"]
    assert control["contaminating_citations"] > 0 and control["contaminated_probes"] > 0
    assert control["contaminated_paired_texts"] > 0
    assert (control["served_citations"], control["contaminating_citations"], control["contaminated_probes"],
            control["contaminated_texts"], control["contaminated_paired_texts"]) == (27918, 6327, 4998, 3219, 3008)


@pytest.mark.scale
def test_both_rows_are_reported_side_by_side_with_intervals(both):
    lines = distinct.format_table(both)
    text = "\n".join(lines)
    assert "gated (filter on, validator on)" in text
    assert "negative control (filter off, validator off)" in text
    assert "rule of three" in text and "Wilson 95%" in text
    assert "distinct served-citation sets" in text
    assert "distinct question texts: 3672; asked in 3 homes 2502, in 2 homes 630, in 1 home 540" in text
    assert "answered citing every expected section" in text
    # a question is its text (DESIGN 6.9): the headline bound is over texts, not (text, home) probes
    assert "contaminated paired question texts 0 of 3132 serving a citation" in text
    assert "rule of three over paired texts: under 0.0958%" in text
    assert "contaminated question texts 0 of 3672 serving a citation" in text


def test_the_control_leaves_the_service_untouched(tmp_path):
    # the switches live in the harness; after a control run the pipeline validates again
    from jurisengine.service import pipeline
    before = (pipeline.validate_citations, pipeline._ungrounded)
    distinct.run(ROOT, tmp_path, control=True, limit=5)
    assert (pipeline.validate_citations, pipeline._ungrounded) == before


@pytest.mark.scale
def test_the_committed_report_is_this_run_byte_for_byte(both):
    lines = [line for line in distinct.format_table(both, ROOT) if not line.startswith("  runtime")]
    committed = (ROOT / "data" / "eval_runs" / "2026-11-16-distinct" / "report.txt").read_bytes()
    assert committed == ("\n".join(lines) + "\n").encode("utf-8")


def test_the_cli_writes_the_report_without_runtime_lines(monkeypatch, tmp_path):
    # CI's scale job writes the report with --report and uploads it, so the committed file comes from CI
    fake = {"gated": {"counts": {"probes": 1, "texts": 1, "with_citations": 1, "contaminated_probes": 0,
                                 "served_citations": 3, "contaminating_citations": 0, "distinct_behaviours": 1,
                                 "texts_with_citations": 1, "contaminated_texts": 0,
                                 "paired_texts_with_citations": 0, "contaminated_paired_texts": 0},
                      "seconds": 1.0, "texts_by_homes": {1: 1}},
            "control": None}
    fake["control"] = fake["gated"]
    monkeypatch.setattr(distinct, "run_both", lambda root, workdir: fake)
    out = tmp_path / "report.txt"
    assert distinct.main([str(ROOT), "--report", str(out)]) == 0
    written = out.read_bytes()
    assert b"runtime" not in written and written.endswith(b"\n") and b"\r" not in written
    lines = [line for line in distinct.format_table(fake, ROOT) if not line.startswith("  runtime")]
    assert written == ("\n".join(lines) + "\n").encode("utf-8")
