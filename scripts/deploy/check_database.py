"""After the version check: a route that reads the database must answer (DESIGN 5.12 "Database
check", #142). `GET <url>/api/trace/<an ID never issued>` opens a connection and runs one read; it
writes nothing and calls no model. Only 404 "unknown trace" passes. Standard library only.

    python scripts/deploy/check_database.py https://<public-url>
"""
import argparse
import http.client
import json
import sys
import time
import urllib.error
import urllib.request
from collections.abc import Callable

# Well formed for the route's ID check (canonical UUID form); trace IDs are random version 4
# UUIDs, and this one has all 122 random bits zero, so it is never issued in practice.
PROBE_ID = "00000000-0000-4000-8000-000000000000"
EXPECTED = {"detail": "unknown trace"}
BODY_SHOWN = 200  # characters of an unexpected body put in the message
TIMEOUT_S = 20.0  # longer than the app's own 10 s connect timeout, so a hung pooler shows as 503

DATABASE_HINT = ("A route that reads the database did not answer as expected. Check first the "
                 "database URL variable JRAG_DATABASE_URL in the host's production settings (the app "
                 "role's string for the pooler) and the app role's password, then redeploy. A code "
                 "rollback does not fix a credential (DESIGN 5.12 Database check).")


def fetch_answer(url: str, timeout: float) -> tuple[int, bytes]:
    """The status and body of a GET; an HTTP error status is an answer here, not a failure."""
    request = urllib.request.Request(url, headers={"Accept": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:  # https only, see main
            return response.status, response.read()
    except urllib.error.HTTPError as error:
        with error:
            return error.code, error.read()


def verdict(status: int, body: bytes) -> str | None:
    """None when the answer is 404 "unknown trace"; otherwise what was wrong with it."""
    shown = repr(body[:BODY_SHOWN].decode("utf-8", "replace"))[:BODY_SHOWN]
    if status != 404:
        return f"the trace route answered HTTP {status}, not 404: {shown}"
    try:
        parsed = json.loads(body.decode("utf-8"))
    except ValueError:  # bad UTF-8 or bad JSON
        parsed = None
    if parsed != EXPECTED:
        return f"the trace route answered HTTP 404 without {json.dumps(EXPECTED)}: {shown}"
    return None


def run(url: str, tries: int, wait: float,
        fetch: Callable[[str, float], tuple[int, bytes]] = fetch_answer,
        sleep: Callable[[float], None] = time.sleep) -> tuple[bool, list[str]]:
    endpoint = url.rstrip("/") + "/api/trace/" + PROBE_ID
    last = "the check made no try (--tries below 1)"
    for attempt in range(1, tries + 1):
        try:
            problem = verdict(*fetch(endpoint, TIMEOUT_S))
        # URLError is an OSError; IncompleteRead and other protocol errors an HTTPException.
        except (OSError, http.client.HTTPException) as error:
            problem = f"no answer from the trace route ({type(error).__name__})"
        if problem is None:
            return True, ["the database answered: the trace route says unknown trace for the probe ID"]
        last = problem
        if attempt < tries:
            sleep(wait)
    return False, [last, DATABASE_HINT]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("url", help="the public URL (repository variable DEPLOY_URL)")
    parser.add_argument("--tries", type=int, default=3)
    parser.add_argument("--wait", type=float, default=10.0, help="seconds between tries")
    args = parser.parse_args(argv)
    if not args.url.startswith("https://"):
        print("the public URL must start with https://", file=sys.stderr)
        return 2
    ok, messages = run(args.url, args.tries, args.wait)
    for line in messages:
        print(line)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
