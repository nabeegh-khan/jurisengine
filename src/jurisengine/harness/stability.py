"""Deterministic yield on the live page (DESIGN 6.14 items 3 and 4).

python -m jurisengine.harness.stability [--base URL] [--asks N] [--out FILE]
Asks each prepared question N times through POST /api/answer and writes a record: date, base URL,
the page's commit (GET /api/version), one line per question and the totals. An ask is identical when
its JSON body, with `trace_id` and `timings` removed at any depth and keys sorted, equals the
question's reference answer (its first HTTP 200 answer that is a JSON object) byte for byte; an ask
that is not HTTP 200, or not a JSON object, is not identical. The HTTP call is a parameter, so counting is tested offline."""
import argparse
import hashlib
import http.client
import json
import re
import sys
import urllib.error
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
BASE = "https://jurisengine-demo.vercel.app"
VOLATILE = frozenset({"trace_id", "timings"})  # the task's definition; the trace's steps are compared
Call = Callable[..., tuple[int, bytes]]


def strip(obj):
    """The object with every VOLATILE key removed, at any depth."""
    if isinstance(obj, dict):
        return {k: strip(v) for k, v in obj.items() if k not in VOLATILE}
    if isinstance(obj, list):
        return [strip(v) for v in obj]
    return obj


def answer_key(body: bytes) -> str:
    """sha256 of the stripped body serialised with sorted keys."""
    canonical = json.dumps(strip(json.loads(body)), sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


@dataclass
class Row:
    id: str
    asks: int = 0
    identical: int = 0
    codes: dict[int, int] = field(default_factory=dict)
    keys: set[str] = field(default_factory=set)
    generators: set[str] = field(default_factory=set)

    @property
    def distinct(self) -> int:
        return len(self.keys)


@dataclass
class Run:
    commit: str
    asks_per_question: int
    rows: list[Row]

    @property
    def identical(self) -> int:
        return sum(r.identical for r in self.rows)

    @property
    def asks_total(self) -> int:
        return sum(r.asks for r in self.rows)


def http_call(base: str = BASE, timeout: int = 60) -> Call:
    def call(method: str, path: str, body: dict | None = None) -> tuple[int, bytes]:
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(base + path, data=data, method=method,
                                     headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.status, r.read()
        except urllib.error.HTTPError as e:
            return e.code, e.read()
        except (OSError, http.client.HTTPException) as e:  # network error, timeout, cut-off read: code -1
            return -1, type(e).__name__.encode()
    return call


def prepared_questions(call: Call) -> list[dict]:
    """The demo's prepared entries that ask a question (the validator entry asks nothing)."""
    status, raw = call("GET", "/api/prepared")
    if status != 200:
        raise RuntimeError(f"GET /api/prepared returned {status}")
    entries = json.loads(raw)
    entries = entries if isinstance(entries, list) else entries["entries"]
    return [e for e in entries if e.get("check") != "validator" and "question" in e]


def request_body(entry: dict) -> dict:
    """What the page posts for a prepared entry: the question, and record_id when the entry has one, else
    location (web/page.html; web/app.py AnswerBody forbids other fields)."""
    body = {"question": entry["question"]}
    for key in ("record_id", "location"):
        if entry.get(key):
            body[key] = entry[key]
            break
    return body


def ask_repeatedly(call: Call, entry: dict, asks: int) -> Row:
    """The reference is the first HTTP 200 answer whose body is a JSON object; other asks are not identical."""
    row, reference = Row(entry["id"]), None
    payload = request_body(entry)
    for _ in range(asks):
        status, body = call("POST", "/api/answer", payload)
        row.asks += 1
        row.codes[status] = row.codes.get(status, 0) + 1
        answer = _object_or_none(body) if status == 200 else None
        if answer is None:
            continue
        key = answer_key(body)
        row.keys.add(key)
        row.generators.add(str(answer.get("generator") or "none"))
        reference = reference or key
        row.identical += key == reference
    return row


def _object_or_none(body: bytes) -> dict | None:
    """The body as a JSON object; None when it is not JSON, or JSON but not an object."""
    try:
        answer = json.loads(body)
    except ValueError:  # json.JSONDecodeError and UnicodeDecodeError are ValueErrors
        return None
    return answer if isinstance(answer, dict) else None


def measure(call: Call, asks: int) -> Run:
    status, raw = call("GET", "/api/version")
    try:
        commit = json.loads(raw).get("commit", "unknown") if status == 200 else "unknown"
    except (ValueError, AttributeError):  # a version page that is not a JSON object
        commit = "unknown"
    return Run(commit, asks, [ask_repeatedly(call, e, asks) for e in prepared_questions(call)])


def record_lines(run: Run, base: str, when: datetime) -> list[str]:
    lines = ["deterministic yield on the live page (DESIGN 6.14 items 3 and 4)",
             f"date: {when.isoformat(timespec='seconds')}", f"base: {base}", f"page commit: {run.commit}",
             f"asks per question: {run.asks_per_question}", f"excluded keys: {', '.join(sorted(VOLATILE))}"]
    for r in run.rows:
        codes = ", ".join(f"{c} x{n}" for c, n in sorted(r.codes.items()))
        lines.append(f"question {r.id}: asks {r.asks}; http {codes}; "
                     f"generator {', '.join(sorted(r.generators)) or 'none'}; distinct answers {r.distinct}; "
                     f"identical to the reference {r.identical}")
    answered = sum(1 for r in run.rows if r.keys)  # a question with a reference answer matches it once
    lines.append(f"total: questions {len(run.rows)}; asks {run.asks_total}; identical to the reference "
                 f"{run.identical}; repeats {run.asks_total - answered}; repeats identical {run.identical - answered}")
    return lines


def _codes(text: str) -> dict[int, int]:
    """'200 x9, 500 x1' -> {200: 9, 500: 1}."""
    return {int(code): int(n) for code, n in re.findall(r"(-?\d+) x(\d+)", text)}


def parse_record(text: str) -> dict:
    """The record's header, rows and totals, as written by record_lines."""
    def one(pattern: str) -> str:
        found = re.findall(pattern, text, re.M)
        if len(found) != 1:
            raise ValueError(f"record: expected one match for {pattern!r}, found {len(found)}")
        return found[0]
    rows = [{"id": i, "asks": int(a), "codes": _codes(c), "generators": g.split(", "), "distinct": int(d),
             "identical": int(s)}
            for i, a, c, g, d, s in re.findall(r"^question (\S+): asks (\d+); http ([^;]+); generator ([^;]+); "
                                               r"distinct answers (\d+); "
                                            r"identical to the reference (\d+)$", text, re.M)]
    questions, asks, identical, repeats, repeats_same = map(int, one(
        r"^total: questions (\d+); asks (\d+); identical to the reference (\d+); repeats (\d+); repeats identical (\d+)$"))
    if questions != len(rows):
        raise ValueError(f"record: total says {questions} questions, {len(rows)} lines")
    return {"date": one(r"^date: (\S+)$"), "commit": one(r"^page commit: (\S+)$"),
            "asks_per_question": int(one(r"^asks per question: (\d+)$")), "rows": rows, "asks": asks,
            "identical": identical, "repeats": repeats, "repeats_identical": repeats_same}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m jurisengine.harness.stability")
    parser.add_argument("--base", default=BASE)
    parser.add_argument("--asks", type=int, default=10)
    parser.add_argument("--out", type=Path, help="write the record here as well as to stdout")
    args = parser.parse_args(argv)
    run = measure(http_call(args.base), args.asks)
    text = "\n".join(record_lines(run, args.base, datetime.now().astimezone())) + "\n"
    sys.stdout.write(text)
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(text, encoding="utf-8", newline="\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
