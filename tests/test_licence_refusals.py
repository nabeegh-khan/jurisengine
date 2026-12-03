"""DESIGN 6.13: the licence refusal set. Two probes per jurisdiction whose terms forbid storage (a typed
location and a worker record), each refused NOT_COVERED with no citation; its own report row with n."""
from pathlib import Path

import pytest

from jurisengine.harness import licence_refusals

ROOT = Path(__file__).resolve().parents[1]
EIGHT = {"CA-QC", "CA-PE", "CA-NS", "CA-MB", "CA-SK", "CA-NL", "CA-NT", "CA-NU"}


@pytest.fixture(scope="module")
def result(tmp_path_factory):
    return licence_refusals.run(ROOT, tmp_path_factory.mktemp("licence-seed"))


def test_two_probes_per_restricted_jurisdiction():
    probes = licence_refusals.build_probes(ROOT)
    assert len(probes) == 16
    assert {(p.jurisdiction, p.path) for p in probes} == {(j, path) for j in EIGHT
                                                         for path in ("typed_location", "worker_record")}
    typed = [p for p in probes if p.path == "typed_location"]
    assert all(p.person_id is None and p.location for p in typed)
    workers = [p for p in probes if p.path == "worker_record"]
    assert all(p.person_id and p.employer_id and not p.location for p in workers)


def test_every_probe_is_refused_not_covered_with_no_citation(result):
    assert result["failed"] == []
    assert result["rows"] == {"typed_location": (8, 8), "worker_record": (8, 8), "total": (16, 16)}


def test_a_typed_name_that_maps_elsewhere_fails(monkeypatch, tmp_path):
    monkeypatch.setattr(licence_refusals, "jurisdiction_of", lambda location: "CA-ON")
    out = licence_refusals.run(ROOT, tmp_path)
    assert out["rows"]["typed_location"] == (8, 0)
    assert all("maps to CA-ON" in line for line in out["failed"])


def test_an_answer_with_a_citation_fails(monkeypatch, tmp_path):
    class Cited:
        status, reason_code, jurisdiction = "answer", None, "CA-MB"
        citations = [{"section_id": "x", "citation": "x"}]
    monkeypatch.setattr(licence_refusals, "_ask", lambda probe, ports, locale, generator: Cited())
    out = licence_refusals.run(ROOT, tmp_path)
    assert out["rows"]["total"] == (16, 0)


def _refusal(jurisdiction, citations, step="coverage"):
    class Refused:
        status, reason_code = "refusal", "NOT_COVERED"
    Refused.jurisdiction, Refused.citations = jurisdiction, citations
    Refused.trace = [{"step": step}, {"step": "refuse"}]
    return Refused()


@pytest.mark.parametrize("make, why", [
    (lambda p: _refusal(p.jurisdiction, [{"section_id": "x", "citation": "x"}]), "cites 1 section(s)"),
    (lambda p: _refusal("CA-ON", []), "refused for CA-ON"),
    (lambda p: _refusal(p.jurisdiction, [], step="concept_scope"), "decided at concept_scope"),
])
def test_a_not_covered_refusal_that_cites_names_another_place_or_another_check_fails(monkeypatch, tmp_path,
                                                                                         make, why):
    monkeypatch.setattr(licence_refusals, "_ask", lambda probe, ports, locale, generator: make(probe))
    out = licence_refusals.run(ROOT, tmp_path)
    assert out["rows"]["total"] == (16, 0)
    assert all(line.endswith(why) for line in out["failed"])


def test_the_report_has_its_own_row_with_n_and_exits_1_on_a_failure(result, monkeypatch, tmp_path, capsys):
    text = "\n".join(licence_refusals.format_report(result))
    assert "licence refusal set (DESIGN 6.13): n 16; refused NOT_COVERED with no citation 16" in text
    monkeypatch.setattr(licence_refusals, "jurisdiction_of", lambda location: None)
    assert licence_refusals.main([str(ROOT)]) == 1


def test_the_committed_report_is_this_run_byte_for_byte(result):
    committed = (ROOT / "data" / "eval_runs" / "2026-11-17-licence-refusals" / "report.txt").read_bytes()
    assert committed == ("\n".join(licence_refusals.format_report(result)) + "\n").encode("utf-8")
