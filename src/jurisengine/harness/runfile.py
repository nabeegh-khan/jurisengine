"""Run files: one JSON line per question, {"question_id", "as_of", "response"} (DESIGN 6.1)."""
import json
from collections import Counter
from collections.abc import Iterable
from datetime import date
from pathlib import Path


class RunFileError(ValueError):
    """A run line is not valid JSON or lacks a field."""


def read_run(path: Path) -> list[dict]:
    """Every problem is a RunFileError naming the file and line (DESIGN 6.1); a byte order
    mark, as PowerShell 5.1 writes, is accepted."""
    lines = []
    # read_text turns CR LF and a bare CR into LF; split on LF only, since an unescaped
    # U+2028 inside a JSON string is legal and str.splitlines() would break it
    for number, raw in enumerate(_read_text(path).split("\n"), start=1):
        raw = raw.rstrip("\r")
        if raw.strip():
            lines.append(_parse_line(path, number, raw))
    return lines


def _read_text(path: Path) -> str:
    try:
        return Path(path).read_text(encoding="utf-8-sig")
    except UnicodeDecodeError:
        raise RunFileError(f"{path}: not UTF-8 text") from None
    except OSError as err:
        raise RunFileError(f"{path}: cannot read ({err.strerror or type(err).__name__})") from None


def _parse_line(path: Path, number: int, raw: str) -> dict:
    try:
        line = json.loads(raw)
        if not isinstance(line, dict):
            raise ValueError("must be a JSON object")
        missing = [k for k in ("question_id", "as_of", "response") if k not in line]
        if missing:
            raise ValueError(f"missing key {', '.join(missing)}")
        line["as_of"] = date.fromisoformat(line["as_of"])
        if not isinstance(line["question_id"], str) or not line["question_id"]:
            raise ValueError("question_id must be a non-empty string")
        if not isinstance(line["response"], dict):
            raise ValueError("response must be an object")
        _check_citations(line["response"].get("citations", []))
    except (ValueError, TypeError, RecursionError) as err:
        raise RunFileError(f"{path} line {number}: {err}") from None
    return line


def _check_citations(citations) -> None:
    """The harness reads each citation's section_id (DESIGN 5 response shape)."""
    if not isinstance(citations, list) or not all(
            isinstance(c, dict) and isinstance(c.get("section_id"), str) and c["section_id"]
        for c in citations):
        raise ValueError("citations must be a list of objects with a non-empty string section_id")


def completeness(question_ids: set[str], run_ids: Iterable[str]) -> list[str]:
    """Missing, duplicated and unknown question IDs, in that order."""
    counts = Counter(run_ids)
    return ([f"missing {q}" for q in sorted(question_ids - set(counts))]
            + [f"duplicated {q}" for q in sorted(q for q, n in counts.items() if n > 1)]
            + [f"unknown {q}" for q in sorted(set(counts) - question_ids)])
