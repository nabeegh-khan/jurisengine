"""The labels directory read by `--labels DIR` (DESIGN 6.4).

item.csv and premise.csv are required; replay_wrong.jsonl, claim_label.csv (hand labels)
and judge_label.csv are optional (absent means nothing to score). Every bad row is a
LabelError naming the file and line; the CLI prints it as one `error:` line, exit 2."""
import csv
import json
from dataclasses import dataclass, field, replace
from datetime import date
from pathlib import Path

from .runfile import _check_citations

CATEGORIES = {"jurisdiction_time", "false_premise", "unanswerable", "foreign_law", "standard"}
CLAIM_LABELS = {"supported", "neutral", "contradicted"}
ITEM_COLUMNS = ("question_id", "category", "gold_claim", "accepted_sections", "as_of")
PREMISE_COLUMNS = ("question_id", "premise", "twin_id", "steps")
LABEL_COLUMNS = ("question_id", "claim_index", "label")


class LabelError(ValueError):
    """A labels file is missing, unreadable or has a bad row."""


@dataclass(frozen=True)
class Item:
    question_id: str
    category: str
    gold_claim: str
    accepted: frozenset[str]
    as_of: date | None
    line: int = 0


@dataclass(frozen=True)
class Premise:
    question_id: str
    false: bool  # True: the question's premise is false
    twin_id: str | None
    steps: int
    line: int = 0


@dataclass(frozen=True)
class Labels:
    items: dict[str, Item]
    premises: dict[str, Premise]
    replay_wrong: list[dict] | None  # None: no replay file
    judge: dict[tuple[str, int], str]
    hand: dict[tuple[str, int], str]
    directory: Path | None = None
    judge_lines: dict[tuple[str, int], int] = field(default_factory=dict)
    hand_lines: dict[tuple[str, int], int] = field(default_factory=dict)


def read_labels(directory: Path) -> Labels:
    directory = Path(directory)
    if not directory.is_dir():
        raise LabelError(f"{directory}: not a labels directory")
    judge_lines: dict[tuple[str, int], int] = {}
    hand_lines: dict[tuple[str, int], int] = {}
    return Labels(
        items=_keyed(directory / "item.csv", ITEM_COLUMNS, _item),
        premises=_keyed(directory / "premise.csv", PREMISE_COLUMNS, _premise),
        replay_wrong=_replay(directory / "replay_wrong.jsonl"),
        judge=_claim_labels(directory / "judge_label.csv", judge_lines),
        hand=_claim_labels(directory / "claim_label.csv", hand_lines),
        directory=directory, judge_lines=judge_lines, hand_lines=hand_lines)


def _rows(path: Path, columns: tuple[str, ...]) -> list[tuple[int, dict]]:
    """(line number, row) pairs; the header is line 1."""
    try:
        with path.open(encoding="utf-8-sig", newline="") as handle:
            reader = csv.DictReader(handle)
            missing = [c for c in columns if c not in (reader.fieldnames or [])]
            if missing:
                raise LabelError(f"{path}: missing column {', '.join(missing)}")
            rows = []
            try:
                for row in reader:
                    rows.append((reader.line_num, row))
            except csv.Error as err:  # e.g. a field over the csv module's size limit
                raise LabelError(f"{path} line {reader.line_num + 1}: {err}") from None
            return rows
    except UnicodeDecodeError:
        raise LabelError(f"{path}: not UTF-8 text") from None
    except OSError as err:
        raise LabelError(f"{path}: cannot read ({err.strerror or type(err).__name__})") from None


def _keyed(path: Path, columns: tuple[str, ...], parse) -> dict:
    out: dict = {}
    for number, row in _rows(path, columns):
        try:
            value = replace(parse(row), line=number)
        except (ValueError, TypeError) as err:
            raise LabelError(f"{path} line {number}: {err}") from None
        if value.question_id in out:
            raise LabelError(f"{path} line {number}: duplicated {value.question_id}")
        out[value.question_id] = value
    return out


def _question_id(row: dict) -> str:
    qid = (row.get("question_id") or "").strip()
    if not qid:
        raise ValueError("question_id must not be empty")
    return qid


def _item(row: dict) -> Item:
    category = (row.get("category") or "").strip()
    if category not in CATEGORIES:
        raise ValueError(f"category must be one of {', '.join(sorted(CATEGORIES))}")
    as_of = (row.get("as_of") or "").strip()
    accepted = frozenset(s.strip() for s in (row.get("accepted_sections") or "").split(";")
                         if s.strip())
    return Item(_question_id(row), category, (row.get("gold_claim") or "").strip(), accepted,
                date.fromisoformat(as_of) if as_of else None)


def _premise(row: dict) -> Premise:
    premise = (row.get("premise") or "").strip()
    if premise not in ("false", "true"):
        raise ValueError("premise must be false or true")
    steps = (row.get("steps") or "").strip()
    if steps not in ("1", "2"):
        raise ValueError("steps must be 1 or 2")
    twin = (row.get("twin_id") or "").strip() or None
    return Premise(_question_id(row), premise == "false", twin, int(steps))


def _claim_labels(path: Path, lines: dict[tuple[str, int], int] | None = None
                  ) -> dict[tuple[str, int], str]:
    if not path.exists():
        return {}
    out: dict[tuple[str, int], str] = {}
    for number, row in _rows(path, LABEL_COLUMNS):
        try:
            key = (_question_id(row), int((row.get("claim_index") or "").strip()))
            label = (row.get("label") or "").strip()
            if label not in CLAIM_LABELS or key[1] < 0:
                raise ValueError(f"label must be one of {', '.join(sorted(CLAIM_LABELS))} "
                                 "and claim_index a non-negative integer")
        except ValueError as err:
            raise LabelError(f"{path} line {number}: {err}") from None
        if key in out:
            raise LabelError(f"{path} line {number}: duplicated {key[0]} claim {key[1]}")
        out[key] = label
        if lines is not None:
            lines[key] = number
    return out


def _replay(path: Path) -> list[dict] | None:
    """Logged wrong responses, one JSON object per line:
    {"error_id", "question_id", "response"[, "as_of"]}."""
    if not path.exists():
        return None
    try:
        text = path.read_text(encoding="utf-8-sig")
    except (UnicodeDecodeError, OSError) as err:
        raise LabelError(f"{path}: cannot read as UTF-8 ({type(err).__name__})") from None
    lines = []
    for number, raw in enumerate(text.split("\n"), start=1):
        if raw.strip():
            try:
                lines.append(_replay_line(raw.rstrip("\r")) | {"line": number})
            except (ValueError, TypeError, RecursionError) as err:
                raise LabelError(f"{path} line {number}: {err}") from None
    return lines


def _replay_line(raw: str) -> dict:
    line = json.loads(raw)
    if not isinstance(line, dict):
        raise ValueError("must be a JSON object")
    missing = [k for k in ("error_id", "question_id", "response") if k not in line]
    if missing:
        raise ValueError(f"missing key {', '.join(missing)}")
    if not isinstance(line["question_id"], str) or not line["question_id"]:
        raise ValueError("question_id must be a non-empty string")
    if not isinstance(line["response"], dict):
        raise ValueError("response must be an object")
    _check_citations(line["response"].get("citations", []))
    if "as_of" in line:
        line["as_of"] = date.fromisoformat(line["as_of"])
    return line
