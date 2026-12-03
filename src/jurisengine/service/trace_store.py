"""Stored answers for trace replay (DESIGN 5.9): one row per answer given, keyed by a random
trace ID, holding the request and the outcome as JSON. Timings are not stored: they describe
one run, not the answer. Both stores serialise the same way, so replay behaves alike on each."""
import json
import uuid
from dataclasses import asdict, fields
from datetime import date

from .pipeline import Outcome, Request

_STORED = [f.name for f in fields(Outcome) if f.name != "timings"]


def is_trace_id(text: str) -> bool:
    """The canonical lowercase hyphenated UUID form answer_trace stores (5.9); checked before any
    store lookup, so a malformed ID never reaches the database (5.11)."""
    try:
        return str(uuid.UUID(text)) == text
    except ValueError:
        return False


def request_json(request: Request) -> str:
    body = asdict(request)
    body["as_of"] = request.as_of.isoformat()
    body["period_from"] = request.period_from.isoformat() if request.period_from else None
    return json.dumps(body, ensure_ascii=False, sort_keys=True)


def outcome_json(outcome: Outcome) -> str:
    body = asdict(outcome)
    return json.dumps({k: body[k] for k in _STORED}, ensure_ascii=False, sort_keys=True)


def request_from(body: dict) -> Request:
    period = body.get("period_from")
    return Request(body["question"], body["person_id"], body["employer_id"], body["jurisdiction"],
                   date.fromisoformat(body["as_of"]), date.fromisoformat(period) if period else None,
                   role=body.get("role"),  # absent in traces stored before DESIGN 5.10
                   # absent before DESIGN 5.26: such requests had 5.7 on and no role step
                   stated_roles=body.get("stated_roles", True), role_step=body.get("role_step"),
                   answered=tuple((code, value) for code, value in body.get("answered", ())))  # before 5.30: ()


def outcome_from(body: dict) -> Outcome:
    return Outcome(**{k: body[k] for k in _STORED})


class MemoryTraceStore:
    """The same interface as PgTraceStore, for the memory adapter and tests."""

    def __init__(self) -> None:
        self._rows: dict[str, tuple[str, str]] = {}

    def put(self, request: Request, outcome: Outcome) -> str:
        trace_id = str(uuid.uuid4())
        self._rows[trace_id] = (request_json(request), outcome_json(outcome))
        return trace_id

    def get(self, trace_id: str) -> tuple[Request, Outcome]:
        if trace_id not in self._rows:
            raise KeyError(f"no stored trace {trace_id}")
        request, outcome = self._rows[trace_id]
        return request_from(json.loads(request)), outcome_from(json.loads(outcome))


class PgTraceStore:
    """answer_trace in Postgres (db/schema.sql); the caller owns the transaction."""

    def __init__(self, conn) -> None:
        self._conn = conn

    def put(self, request: Request, outcome: Outcome) -> str:
        trace_id = str(uuid.uuid4())
        self._conn.execute("INSERT INTO answer_trace (trace_id, request, outcome) VALUES (%s, %s, %s)",
                           (trace_id, request_json(request), outcome_json(outcome)))
        return trace_id

    def get(self, trace_id: str) -> tuple[Request, Outcome]:
        row = self._conn.execute("SELECT request::text, outcome::text FROM answer_trace WHERE trace_id = %s",
                                 (trace_id,)).fetchone()
        if row is None:
            raise KeyError(f"no stored trace {trace_id}")
        return request_from(json.loads(row[0])), outcome_from(json.loads(row[1]))
