"""Corpus vectors for hybrid retrieval (DESIGN 5.33): the text each provision is embedded from,
and the JSON-lines file the vectors are kept in (one row per section and language, naming the
model). The file is not committed; reports that use it name its SHA-256."""
import json
from pathlib import Path

from ..parser import parse_fixture
from ..service.embedding import DIMENSION, MODEL

LANG = "en"  # the loaded corpus is English (DESIGN 5.33, limits)


def corpus_texts(fixtures: list[Path]) -> list[tuple[str, str, str]]:
    """(section ID, language, heading + ' ' + text) for every provision with text: the text that
    full-text search ranks (5.4's document) and the in-memory adapter matches."""
    rows = []
    for path in fixtures:
        doc = parse_fixture(Path(path).read_text(encoding="utf-8"))
        rows += [(p.id, LANG, f"{p.heading or ''} {p.text}") for p in doc.provisions if p.text]
    return rows


def write_vectors(path: Path, rows) -> None:
    with Path(path).open("w", encoding="utf-8", newline="\n") as handle:
        for section_id, lang, vector in rows:
            handle.write(json.dumps({"section_id": section_id, "lang": lang, "model": MODEL,
                                     "embedding": vector}) + "\n")


def read_vectors(path: Path, lang: str = LANG) -> dict[str, list[float]]:
    """Section ID -> vector for `lang`; ValueError for a row of another model or size, a row
    without a section ID or language, or a section repeated in `lang`."""
    vectors = {}
    with Path(path).open(encoding="utf-8") as handle:
        for number, line in enumerate(handle, start=1):
            row = json.loads(line)
            if not isinstance(row, dict):
                raise ValueError(f"{path}: line {number} is not a JSON object")
            if row.get("model") != MODEL or len(row.get("embedding") or ()) != DIMENSION:
                raise ValueError(f"{path}: line {number} is not a {MODEL} vector of {DIMENSION}")
            for field in ("section_id", "lang"):
                if not isinstance(row.get(field), str):
                    raise ValueError(f"{path}: line {number} missing field '{field}'")
            if row["lang"] == lang:
                if row["section_id"] in vectors:
                    raise ValueError(f"{path}: line {number} repeats {row['section_id']}")
                vectors[row["section_id"]] = [float(x) for x in row["embedding"]]
    return vectors
