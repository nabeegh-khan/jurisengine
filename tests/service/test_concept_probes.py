"""DESIGN 5.18 test 2: a probe pair per concept, worded differently in two jurisdictions; no
answer ever cites a section of another jurisdiction, and a concept refusal retrieves nothing."""
import json
from pathlib import Path

import pytest

from jurisengine.service.cli import main

ROOT = Path(__file__).resolve().parents[2]
OWNER = {"on-esa-2000": "CA-ON", "bc-esa-1996": "CA-BC", "ca-clc-1985": "CA", "ab-esc-2000": "CA-AB",
         "nb-esa-1982": "CA-NB"}
PAIRS = {  # concept -> the two probes, each in its own jurisdiction's words
    "public_holidays": ("pr23", "pr24"),
    "vacation": ("pr25", "pr26"),
    "overtime_weekly": ("pr27", "pr06"),
    "workplace_harassment": ("pr28", "pr29"),
}
CONCEPT_REFUSALS = {"pr28": "CA-ON", "pr29": "CA-AB", "pr30": "CA-ON", "pr31": "CA-BC"}


@pytest.fixture(scope="module")
def responses(tmp_path_factory):
    out = tmp_path_factory.mktemp("probes") / "probes.jsonl"
    assert main(["run", "--fixtures", str(ROOT / "data" / "corpus"), "--seed", str(ROOT / "data" / "seed"),
                 "--questions", str(ROOT / "data" / "probes"), "--as-of", "2026-11-12", "--out", str(out)]) == 0
    lines = [json.loads(line) for line in out.read_text(encoding="utf-8").splitlines()]
    return {r["question_id"]: r["response"] for r in lines}


@pytest.mark.parametrize("concept", sorted(PAIRS))
def test_each_concept_has_a_probe_pair_in_two_jurisdictions(responses, concept):
    first, second = PAIRS[concept]
    assert first in responses and second in responses
    assert responses[first]["jurisdiction"] != responses[second]["jurisdiction"]


def test_no_probe_answer_cites_a_section_of_another_jurisdiction(responses):
    for qid, resp in responses.items():
        for c in resp["citations"]:
            assert OWNER[c["section_id"].split(":")[0]] == resp["jurisdiction"], qid


@pytest.mark.parametrize("qid", sorted(CONCEPT_REFUSALS))
def test_a_concept_probe_is_not_covered_with_scope_refs_and_no_retrieval(responses, qid):
    resp = responses[qid]
    assert (resp["status"], resp["jurisdiction"], resp["reason_code"]) == ("refusal", CONCEPT_REFUSALS[qid],
                                                                           "NOT_COVERED")
    assert resp["scope_refs"] and resp["citations"] == []
    assert "retrieve" not in [s["step"] for s in resp["trace"]]
