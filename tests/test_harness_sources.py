"""The committed baseline run re-scores to its committed files (DESIGN 6.4 "Reproducible")."""
import hashlib
import json
from pathlib import Path

from jurisengine.harness.__main__ import main as harness
from jurisengine.harness.sources import corpus_sha256, main as sources, section_ids

ROOT = Path(__file__).resolve().parents[1]
RUN_DIR = ROOT / "data" / "eval_runs" / "2026-11-13-baseline"
RUN = RUN_DIR / "regression-run.jsonl"
CORPUS = ROOT / "data" / "corpus"


def test_sources_regenerate_byte_for_byte(tmp_path):
    out = tmp_path / "sources.jsonl"
    assert sources(["--run", str(RUN), "--fixtures", str(CORPUS), "--out", str(out)]) == 0
    assert out.read_bytes() == (RUN_DIR / "sources.jsonl").read_bytes()


def test_committed_run_rescores_to_the_committed_report(capsys):
    args = ["--run", str(RUN), "--fixtures", str(CORPUS), "--seed", str(ROOT / "data" / "seed"),
            "--questions", str(ROOT / "data" / "regression"),
            "--labels", str(ROOT / "data" / "labels" / "regression")]
    harness(args)
    assert capsys.readouterr().out.encode("utf-8") == (RUN_DIR / "report.txt").read_bytes()


def test_cited_and_retrieved_sections_are_both_recorded():
    response = {"citations": [{"section_id": "a:s1"}],
                "trace": [{"step": "retrieve", "pinned": ["a:s2"],
                           "hits": [{"section_id": "a:s3", "score": 1.0}]},
                          {"step": "generate", "cited": ["a:s1", "a:s4"]}]}
    assert section_ids([{"response": response}]) == ["a:s1", "a:s2", "a:s3", "a:s4"]


def test_sha256_is_of_the_text_with_lf_line_endings(tmp_path):
    crlf, lf = tmp_path / "crlf.txt", tmp_path / "lf.txt"
    crlf.write_bytes(b"line one\r\nline two\r\n")
    lf.write_bytes(b"line one\nline two\n")
    assert corpus_sha256(crlf) == corpus_sha256(lf) == hashlib.sha256(lf.read_bytes()).hexdigest()


def test_every_line_names_text_file_and_hash():
    lines = [json.loads(l) for l in (RUN_DIR / "sources.jsonl").read_text("utf-8").splitlines()]
    assert lines and all(set(l) == {"section_id", "corpus_file", "sha256", "text"} for l in lines)
    assert [l["section_id"] for l in lines] == sorted(l["section_id"] for l in lines)
