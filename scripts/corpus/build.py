"""Build data/corpus/<id>.txt from the downloads in data/raw/.

Run from the repository root:  python -I scripts/corpus/build.py
(-I keeps the downloaded files' directory off the import path.)
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from corpus import alberta_html, bc_html, canada_xml, instruments, nb_html, ontario_doc  # noqa: E402
from corpus.fixture import render  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
RAW, OUT = ROOT / "data" / "raw", ROOT / "data" / "corpus"


def build() -> list[Path]:
    jobs = [
        (instruments.ON, lambda: ontario_doc.classify(ontario_doc.paragraphs((RAW / "on" / "00e41_e.doc").read_bytes()))),
        (instruments.BC, lambda: bc_html.parse((RAW / "bc" / "96113_01.html").read_text(encoding="utf-8"))),
        (instruments.CA, lambda: canada_xml.parse((RAW / "ca" / "L-2.xml").read_bytes(), part="PART III")),
        (instruments.AB, lambda: alberta_html.parse((RAW / "ab" / "e09.html").read_text(encoding="utf-8"))),
        # the statute text is UTF-8; bytes in the page furniture after it are not (docs/CORPUS.md section 1)
        (instruments.NB, lambda: nb_html.parse((RAW / "nb" / "E-7.2.html").read_bytes().decode("utf-8", "replace"))),
    ]
    OUT.mkdir(parents=True, exist_ok=True)
    written = []
    for header, convert in jobs:
        path = OUT / f"{header.instrument}.txt"
        path.write_text(render(header, convert()), encoding="utf-8", newline="\n")
        written.append(path)
    return written


if __name__ == "__main__":
    for p in build():
        print(p.relative_to(ROOT), p.stat().st_size)
