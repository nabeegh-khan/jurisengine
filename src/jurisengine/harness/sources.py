"""python -m jurisengine.harness.sources --run RUN.jsonl --fixtures DIR --out FILE

Writes sources.jsonl for a scored run (DESIGN 6.4 "Reproducible"): one line per section
cited or retrieved in the run (citations, trace retrieve pinned and hits, trace generate
cited), sorted by ID, with its stored text and the SHA-256 of the corpus file it came from.
The hash is over the file's text with LF line endings, so a Windows checkout (CR LF) and
CI give the same value. A section ID not in the corpus is written with null text and file.
"""
import argparse
import hashlib
import json
import sys
from collections.abc import Iterable
from pathlib import Path

from ..parser import parse_fixture
from .runfile import RunFileError, read_run


def section_ids(run: Iterable[dict]) -> list[str]:
    ids: set[str] = set()
    for line in run:
        response = line["response"]
        ids.update(c["section_id"] for c in response.get("citations") or [])
        for step in response.get("trace") or []:
            if step.get("step") == "retrieve":
                ids.update(step.get("pinned") or [])
                ids.update(h["section_id"] for h in step.get("hits") or [])
            elif step.get("step") == "generate":
                ids.update(step.get("cited") or [])
    return sorted(ids)


def corpus_sha256(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def corpus_sections(fixtures: Path) -> dict[str, tuple[str, str, str]]:
    """section ID -> (stored text, corpus file name, SHA-256), from the same fixture files
    and parser the harness snapshot uses (snapshot.build_snapshot)."""
    out: dict[str, tuple[str, str, str]] = {}
    for file in sorted(Path(fixtures).glob("*.txt")):
        doc = parse_fixture(file.read_text(encoding="utf-8"))
        digest = corpus_sha256(file)
        for provision in doc.provisions:
            out[provision.id] = (provision.text, file.name, digest)
    return out


def source_lines(run: Iterable[dict], fixtures: Path) -> list[str]:
    corpus = corpus_sections(fixtures)
    lines = []
    for sid in section_ids(run):
        text, name, digest = corpus.get(sid, (None, None, None))
        lines.append(json.dumps({"section_id": sid, "corpus_file": name, "sha256": digest,
                                 "text": text}, ensure_ascii=False))
    return lines


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m jurisengine.harness.sources")
    parser.add_argument("--run", type=Path, required=True)
    parser.add_argument("--fixtures", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        run = read_run(args.run)
    except RunFileError as err:
        print(f"error: {err}", file=sys.stderr)
        return 2
    text = "".join(line + "\n" for line in source_lines(run, args.fixtures))
    args.out.write_bytes(text.encode("utf-8"))  # LF on every platform
    return 0


if __name__ == "__main__":
    sys.exit(main())
