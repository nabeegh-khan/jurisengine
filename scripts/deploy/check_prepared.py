"""After a hosted reload (DESIGN 5.12 "Hosted reload", #177): ask the public page every prepared
entry as the page asks it, and pass only when each answer's status, jurisdiction and refusal code
equal the entry's `expect`. Reads the page's own GET /api/prepared, so it checks what the deployed
page offers. It asks the page only: no database connection. Each question adds one trace row, and
an answer may call the model under the page's budget cap. Standard library only.

    python scripts/deploy/check_prepared.py https://<public-url>
"""
import argparse
import http.client
import json
import sys
import urllib.error
import urllib.request
from collections.abc import Callable
from pathlib import Path

FIELDS = ("status", "jurisdiction", "reason_code")
TIMEOUT_S = 30.0  # an answer runs the pipeline and may call the model
BODY_SHOWN = 160

Fetch = Callable[[str, str, bytes | None, float], tuple[int, bytes]]


def fetch_answer(method: str, url: str, body: bytes | None, timeout: float) -> tuple[int, bytes]:
    """The status and body of one request; an HTTP error status is an answer here, not a failure."""
    headers = {"Accept": "application/json"}
    if body is not None:
        headers["Content-Type"] = "application/json"
    request = urllib.request.Request(url, data=body, headers=headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:  # https only, see main
            return response.status, response.read()
    except urllib.error.HTTPError as error:
        with error:
            return error.code, error.read()


def _shown(body: bytes) -> str:
    return repr(body[:BODY_SHOWN].decode("utf-8", "replace"))


def _json(status: int, body: bytes):
    """The parsed JSON of a 200 answer, or None."""
    if status != 200:
        return None
    try:
        return json.loads(body.decode("utf-8"))
    except ValueError:
        return None


def _call(fetch: Fetch, method: str, url: str, body: bytes | None, timeout: float):
    """(status, body) or (None, the error class) when there was no answer."""
    try:
        return fetch(method, url, body, timeout)
    except (OSError, http.client.HTTPException) as error:  # URLError is an OSError
        return None, type(error).__name__


def _version(fetch: Fetch, base: str, timeout: float) -> str:
    status, body = _call(fetch, "GET", base + "/api/version", None, timeout)
    info = _json(status, body) if status is not None else None
    if isinstance(info, dict) and info.get("commit"):
        return f"page version: commit {info['commit']}" + (f", region {info['region']}" if info.get("region") else "")
    return "page version: could not be read (not fatal)"


def _ask(fetch: Fetch, base: str, entry: dict, timeout: float) -> str | None:
    """None when the answer matches the entry's expect; otherwise what was wrong."""
    if entry.get("check") == "validator":
        status, body = _call(fetch, "POST", base + "/api/validator-check", None, timeout)
    else:
        payload = json.dumps({"question": entry["question"], "record_id": entry["record_id"]}).encode("utf-8")
        status, body = _call(fetch, "POST", base + "/api/answer", payload, timeout)
    if status is None:
        return f"no answer ({body})"
    answer = _json(status, body)
    if not isinstance(answer, dict):
        return f"HTTP {status}: {_shown(body)}"
    wrong = [f"{f} {answer.get(f)!r}, expected {entry['expect'].get(f)!r}"
             for f in FIELDS if answer.get(f) != entry["expect"].get(f)]
    return "; ".join(wrong) or None


PREPARED = Path(__file__).resolve().parents[2] / "data" / "demo" / "prepared.json"
COMPARED = ("question", "record_id", "check", "expect")  # what decides how an entry is asked and judged


def _valid(entry) -> bool:
    return (isinstance(entry, dict) and isinstance(entry.get("id"), str) and isinstance(entry.get("expect"), dict)
            and all(f in entry["expect"] for f in FIELDS)
            and (entry.get("check") == "validator"
                 or (isinstance(entry.get("question"), str) and isinstance(entry.get("record_id"), str))))


def _list_problems(entries: list[dict], expected: list[dict]) -> tuple[list[str], set[str]]:
    """FAIL lines when the page's list is not this checkout's file, and the ids that must not count as
    matching: a stale or wrong deployment must not pass "N of N" (verifier pass 1 on #193, S3; delta)."""
    page = {e["id"]: e for e in entries}
    repo = {e["id"]: e for e in expected}
    ids = [e["id"] for e in entries]
    twice = list(dict.fromkeys(i for i in ids if ids.count(i) > 1))
    differing = [i for i in repo if i in page and any(page[i].get(f) != repo[i].get(f) for f in COMPARED)]
    lines = [f"FAIL {i}: missing from the page's prepared list" for i in repo if i not in page]
    lines += [f"FAIL {i}: on the page but not in data/demo/prepared.json" for i in page if i not in repo]
    lines += [f"FAIL {i}: on the page's list more than once" for i in twice]
    lines += [f"FAIL {i}: the page's entry differs from data/demo/prepared.json" for i in differing]
    return lines, set(differing) | set(twice)


def run(url: str, fetch: Fetch = fetch_answer, timeout: float = TIMEOUT_S,
        expected: list[dict] | None = None) -> tuple[bool, list[str]]:
    """`expected`: the repository's prepared list; when given, the page's list must equal it."""
    base = url.rstrip("/")
    lines = [_version(fetch, base, timeout)]
    status, body = _call(fetch, "GET", base + "/api/prepared", None, timeout)
    if status is None:
        return False, lines + [f"the prepared list: no answer ({body})"]
    entries = _json(status, body)
    if not isinstance(entries, list) or not entries or not all(_valid(e) for e in entries):
        return False, lines + [f"the prepared list is missing or malformed: HTTP {status}: {_shown(body)}"]
    differences, uncounted = _list_problems(entries, expected) if expected is not None else ([], set())
    lines += differences
    ok = not differences
    passed = set()
    for entry in entries:
        problem = _ask(fetch, base, entry, timeout)
        ok = ok and problem is None
        if problem is None and entry["id"] not in uncounted:
            passed.add(entry["id"])
        lines.append(f"{'PASS' if problem is None else 'FAIL'} {entry['id']}" + (f": {problem}" if problem else ""))
    # counted against the repository's list when given, so a shorter page list never reads "N of N"
    wanted = [e["id"] for e in expected] if expected is not None else [e["id"] for e in entries]
    lines.append(f"{sum(i in passed for i in wanted)} of {len(wanted)} prepared entries match")
    return ok, lines


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("url", help="the public URL (repository variable DEPLOY_URL)")
    parser.add_argument("--timeout", type=float, default=TIMEOUT_S, help="seconds per request")
    args = parser.parse_args(argv)
    if not args.url.startswith("https://"):
        print("the public URL must start with https://", file=sys.stderr)
        return 2
    if hasattr(sys.stdout, "reconfigure"):  # a redirected stdout on Windows is cp1252: never a traceback
        sys.stdout.reconfigure(errors="backslashreplace")
    expected = json.loads(PREPARED.read_text(encoding="utf-8"))
    ok, lines = run(args.url, timeout=args.timeout, expected=expected)
    for line in lines:
        print(line)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
