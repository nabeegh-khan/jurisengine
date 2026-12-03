"""Saved-reply batches (DESIGN 6.3): one variant per JSON line, plus the generator and model."""
import json
from pathlib import Path

from .variants import Variant

FIELDS = ("case_id", "base_id", "kind", "text")


def write_batch(path: Path, variants: list[Variant], generator: str, model: str | None) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as f:
        for v in variants:
            f.write(json.dumps({"case_id": v.case_id, "base_id": v.base_id, "kind": v.kind,
                                "text": v.text, "generator": generator, "model": model},
                               ensure_ascii=False) + "\n")
    return path


def read_batch(path: Path) -> list[Variant]:
    """Every variant in the file. A bad line raises ValueError("<file> line <n>: <what>")."""
    return [variant for _, variant in read_numbered(path)]


def read_numbered(path: Path) -> list[tuple[int, Variant]]:
    """(line number, variant) for every non-blank line; errors as in `read_batch`."""
    variants, seen = [], set()
    for number, line in enumerate(_lines(path), start=1):
        try:
            text = line.decode("utf-8")
            if not text.strip():
                continue
            variant = _variant(text, seen)
        except UnicodeDecodeError:
            raise ValueError(f"{path} line {number}: not valid UTF-8") from None
        except ValueError as error:
            raise ValueError(f"{path} line {number}: {error}") from None
        seen.add(variant.case_id)
        variants.append((number, variant))
    return variants


def _lines(path: Path) -> list[bytes]:
    """The file's lines as bytes, a leading UTF-8 byte order mark dropped (as the demo's
    readers do with utf-8-sig); an unreadable path is a ValueError naming it."""
    try:
        data = Path(path).read_bytes()
    except OSError as error:
        raise ValueError(f"{path}: cannot read the batch ({error.strerror or error})") from None
    return data.removeprefix(b"\xef\xbb\xbf").splitlines()


def _variant(line: str, seen: set[str]) -> Variant:
    """One line as a Variant; ValueError says what is wrong with it."""
    try:
        row = json.loads(line)
    except json.JSONDecodeError as error:
        raise ValueError(f"invalid JSON ({error.msg})") from None
    if not isinstance(row, dict):
        raise ValueError("not a JSON object")
    missing = [k for k in FIELDS if k not in row]
    if missing:
        raise ValueError(f"missing key(s) {', '.join(missing)}")
    wrong = [k for k in FIELDS if not isinstance(row[k], str)]
    if wrong:
        raise ValueError(f"{', '.join(wrong)} must be a string")
    if row["case_id"] in seen:
        raise ValueError(f"duplicate case_id {row['case_id']}")
    return Variant(*(row[k] for k in FIELDS))
