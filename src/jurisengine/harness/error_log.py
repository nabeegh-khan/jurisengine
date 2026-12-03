"""Error log of real mistakes (DESIGN 6.5): load and check the rows, score a response against a
row, and replay a row's request through today's pipeline (memory adapter, extractive generator).

First fill: the input checks cover JSON lines that are objects, the keys (top level, request,
wrong, expected), the id format, cause, outcome (in its list and borne out by the data),
statuses, reason codes, ISO dates, citation shape, and the types of expected sections and
notices, and that each notice key is in the English locale. Not checked yet (listed in the pull
request): seed ids; stored and in-force sections; a notice key whose placeholders are not
exactly `{jurisdiction_name}` (DESIGN 5.34); notices with a null wrong.jurisdiction; `role`; the `source` and
`fix_commit` formats; regression_test present exactly on fixed rows, and naming a test that
exists."""
from __future__ import annotations

import json
import re
from datetime import date
from functools import lru_cache
from pathlib import Path

from ..reference import REASON_CODES, display_name
from ..service.cli import open_ports, response_dict
from ..service.locale import load_locale
from ..service.pipeline import Request, answer
from .context import Context, Result
from .scored import correct_outcome

ROOT = Path(__file__).resolve().parents[3]
KEYS = ("id", "request", "wrong", "expected", "wrong_value", "correct_value", "cause", "outcome",
        "source", "fix_commit", "regression_test", "process_rule")
NESTED_KEYS = {
    "request": ("question", "as_of", "person_id", "employer_id", "jurisdiction", "period_from",
                "role"),
    "wrong": ("status", "jurisdiction", "reason_code", "citations", "caveats"),
    "expected": ("status", "reason_code", "sections", "jurisdiction", "notices"),
}
CAUSES = ("ranking", "topic_rule", "scope_rule", "foreign_law_detection", "named_instrument",
          "text_normalisation", "exemption", "other")
OUTCOMES = ("refused_should_answer", "answered_should_refuse", "wrong_reason",
            "wrong_jurisdiction", "wrong_section", "missing_notice")
STATUSES = ("answer", "refusal")
ISO_DATE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
ROW_ID = re.compile(r"e[0-9]{3,}")


class InputError(ValueError):
    """A log row that breaks DESIGN 6.5's input checks (exit 2, as 6.1 input errors)."""


def load_rows(path: Path) -> list[dict]:
    rows = []
    for number, line in enumerate(Path(path).read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        try:
            row = json.loads(line)
        except json.JSONDecodeError as error:
            raise InputError(f"line {number}: not JSON ({error.msg})") from None
        if not isinstance(row, dict):
            raise InputError(f"line {number}: a row must be a JSON object")
        rows.append(row)
    seen: set[str] = set()
    for row in rows:
        _check(row)
        if row["id"] in seen:
            raise InputError(f"row {row['id']}: duplicate id")
        seen.add(row["id"])
    return rows


def _check(row: dict) -> None:
    rid = row.get("id", "?")
    _check_keys(rid, "row", row, KEYS)
    if not isinstance(row["id"], str) or not ROW_ID.fullmatch(row["id"]):
        raise InputError(f"row {rid}: id must look like e001")
    for part, keys in NESTED_KEYS.items():
        if not isinstance(row[part], dict):
            raise InputError(f"row {rid}: {part} must be an object")
        _check_keys(rid, part, row[part], keys)
    if not isinstance(row["process_rule"], str) or not row["process_rule"].strip():
        raise InputError(f"row {rid}: process_rule must be a non-empty string (DESIGN 6.5)")
    if row["cause"] not in CAUSES:
        raise InputError(f"row {rid}: cause {row['cause']!r} not in {CAUSES}")
    for part in ("wrong", "expected"):
        _check_response(rid, part, row[part])
    _check_dates(rid, row["request"])
    if row["outcome"] not in OUTCOMES:
        raise InputError(f"row {rid}: outcome {row['outcome']!r} not in {OUTCOMES}")
    holds = computed_outcome(row)
    if holds is None:
        raise InputError(f"row {rid}: no outcome holds: the wrong response scores right")
    if row["outcome"] != holds:
        raise InputError(f"row {rid}: outcome {row['outcome']!r}, the data bear out {holds!r}")


def _check_keys(rid: str, where: str, body: dict, keys: tuple[str, ...]) -> None:
    missing = [k for k in keys if k not in body]
    unknown = [k for k in body if k not in keys]
    if missing or unknown:
        raise InputError(f"row {rid}: {where} missing {missing} / unknown {unknown} key(s)")


def _check_response(rid: str, part: str, body: dict) -> None:
    status, code = body["status"], body["reason_code"]
    if status not in STATUSES:
        raise InputError(f"row {rid}: {part}.status {status!r} not in {STATUSES}")
    if status == "refusal" and code not in REASON_CODES:
        raise InputError(f"row {rid}: {part}.reason_code {code!r} is not a known code")
    if status == "answer" and code is not None:
        raise InputError(f"row {rid}: {part}.reason_code must be null for an answer")
    if part == "expected":
        sections, notices = body["sections"], body["notices"]
        if (not isinstance(sections, list) or not all(isinstance(s, str) for s in sections)
                or (status == "answer") != bool(sections)):
            raise InputError(f"row {rid}: expected.sections must be section ids, non-empty for "
                             "an answer and empty for a refusal")
        if notices is not None and (not isinstance(notices, list)
                                    or not all(isinstance(n, str) for n in notices)):
            raise InputError(f"row {rid}: expected.notices must be null or a list of locale keys")
        if notices and status != "answer":
            raise InputError(f"row {rid}: expected.notices on a refusal")
        unknown = [n for n in notices or [] if n not in load_locale("en")]
        if unknown:
            raise InputError(f"row {rid}: expected.notices: unknown locale key(s) {unknown}")
        return
    citations, caveats = body["citations"], body["caveats"]
    if not isinstance(citations, list) or not all(
            isinstance(c, dict) and isinstance(c.get("section_id"), str) for c in citations):
        raise InputError(f"row {rid}: wrong.citations must be a list of objects with section_id")
    if not isinstance(caveats, list) or not all(isinstance(c, str) for c in caveats):
        raise InputError(f"row {rid}: wrong.caveats must be a list of texts")


def _check_dates(rid: str, request: dict) -> None:
    for key in ("as_of", "period_from"):
        value = request[key]
        if value is None and key == "period_from":
            continue
        if not isinstance(value, str) or not ISO_DATE.fullmatch(value):
            raise InputError(f"row {rid}: request.{key} {value!r} is not an ISO date (YYYY-MM-DD)")
        try:
            date.fromisoformat(value)
        except ValueError:
            raise InputError(f"row {rid}: request.{key} {value!r} is not a valid date") from None


def computed_outcome(row: dict) -> str | None:
    """The first outcome that holds, in DESIGN 6.5's order; None when the wrong response scores
    right (no outcome holds)."""
    wrong, expected = row["wrong"], row["expected"]
    if wrong["status"] == "refusal" and expected["status"] == "answer":
        return "refused_should_answer"
    if wrong["status"] == "answer" and expected["status"] == "refusal":
        return "answered_should_refuse"
    if wrong["status"] == "refusal" and wrong["reason_code"] != expected["reason_code"]:
        return "wrong_reason"
    if expected["jurisdiction"] and expected["jurisdiction"] != wrong["jurisdiction"]:
        return "wrong_jurisdiction"
    if wrong["status"] == "answer" and not is_right(
            {**row, "expected": {**expected, "notices": None}}, wrong):
        return "wrong_section"
    if expected["notices"] and not is_right(row, wrong):
        return "missing_notice"
    return None


def is_right(row: dict, response: dict) -> bool:
    """correct_outcome (6.1) over the row's own context, the expected jurisdiction when given,
    and every expected notice, rendered in English, among the response's caveats."""
    expected = row["expected"]
    question = {"id": row["id"], "expected": expected["status"],
                "expected_reason": expected["reason_code"]}
    ctx = Context(expected={row["id"]: set(expected["sections"])})
    as_of = date.fromisoformat(row["request"]["as_of"])
    if not correct_outcome(ctx, Result(question, response, as_of)):
        return False
    if expected.get("jurisdiction") and response.get("jurisdiction") != expected["jurisdiction"]:
        return False
    locale = load_locale("en")
    caveats = response.get("caveats") or []
    return all(locale[key].format(jurisdiction_name=display_name(response.get("jurisdiction"))) in caveats
               for key in expected.get("notices") or [])


def replay(row: dict, ports=None) -> dict:
    """The row's request through today's pipeline (6.5 non-recurrence), in the run-file shape.
    `ports` default to the memory adapter over the repository's data/corpus and data/seed (the
    pytest case); the --error-log CLI passes the ports of its --fixtures and --seed."""
    req = row["request"]
    request = Request(question=req["question"], person_id=req["person_id"],
                      employer_id=req["employer_id"], jurisdiction=req["jurisdiction"],
                      as_of=date.fromisoformat(req["as_of"]),
                      period_from=date.fromisoformat(req["period_from"]) if req["period_from"] else None,
                      role=req["role"])
    ports = _ports() if ports is None else ports
    return response_dict(answer(request, ports, load_locale("en")), row["id"], request.as_of)


@lru_cache(maxsize=1)
def _ports():
    manager = open_ports("memory", ROOT / "data" / "corpus", ROOT / "data" / "seed", "en")
    return manager.__enter__()  # memory adapter: nothing to close; kept for the test session
