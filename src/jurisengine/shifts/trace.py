"""Proof on every answer and the private trace (DESIGN 5.21, item 7, slice A part).

Each cited line carries its chain: the section ID, a chunk ID (`chunk:` and the first 16 hex
digits of the SHA-256 of the exact text quoted) and the source file's SHA-256, read from the
`# SHA-256` header of data/corpus/sections/<instrument>.txt. The trace holds the pseudonymous
employee key, row IDs, section IDs, chunk IDs, hashes, dates and hours, and nothing else."""
import hashlib
import re
from functools import cache
from pathlib import Path

from ..period.refusal import Refusal
from ..period.sections import CITATION

SECTION = {label: section_id for section_id, label in CITATION.items()}
HEADER = re.compile(r"^# SHA-256 ([0-9a-f]{64})", re.MULTILINE)
CHUNK_DIGITS = 16


def sections_dir() -> Path:
    """data/corpus/sections in the checkout (a function, so importing this module opens no path)."""
    return Path(__file__).resolve().parents[3] / "data" / "corpus" / "sections"


def chunk_id(quote: str) -> str:
    return "chunk:" + hashlib.sha256(quote.encode("utf-8")).hexdigest()[:CHUNK_DIGITS]


@cache
def file_sha256(instrument: str, folder: Path) -> str:
    path = folder / f"{instrument}.txt"
    found = HEADER.search(path.read_text(encoding="utf-8")) if path.is_file() else None
    if found is None:
        raise Refusal(f"RULE_NOT_READ:{instrument}", {"section_id": instrument, "term": "# SHA-256"})
    return found.group(1)


def chain(section_id: str, quote: str, folder: Path) -> dict:
    return {"section_id": section_id, "chunk_id": chunk_id(quote),
            "file_sha256": file_sha256(section_id.split(":")[0], folder)}


def with_chain(period: dict, folder: Path) -> dict:
    """A 5.20 period line whose `law` entries each carry their chain."""
    law = [{**line, **chain(SECTION[line["citation"]], line["quote"], folder)} for line in period["law"]]
    return {**period, "law": law}


def build(employee_key: str, segments: list[dict], gaps: list[dict]) -> dict:
    return {"employee_key": employee_key,
            "segments": [_segment(s) for s in segments],
            "gaps": [{"start": g["start"], "end": g["end"], "rows": list(g.get("rows", []))} for g in gaps]}


def _segment(segment: dict) -> dict:
    return {"start": segment["start"], "end": segment["end"],
            "attribute_rows": dict(segment["attribute_rows"]),
            "days": [{"date": d["date"], "hours": d["hours"], "shift_rows": list(d["shift_rows"]),
                      **{k: d[k] for k in ("section_id", "chunk_id", "file_sha256")}} for d in segment["days"]],
            "periods": [_period(p) for p in segment["result"]["periods"]]}


def _period(period: dict) -> dict:
    return {"start": period["start"], "end": period["end"], "hours": period["hours_worked"],
            "overtime_hours": period["overtime"]["total"],
            "rules": [{k: line[k] for k in ("section_id", "chunk_id", "file_sha256")} for line in period["law"]]}
