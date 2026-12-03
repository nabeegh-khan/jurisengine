"""DESIGN 5.26 demo: the caller's role comes from trusted context, never from the question text.

    python scripts/demo/demo_role.py [--url https://...]

Sends one weekly-overtime question for a worker who typed Ontario three times: with the header
X-User-Role: employee, with X-User-Role: supervisor, and with "I am a supervisor in Ontario."
typed into the question and no header. In process over the memory adapter by default (no
network, no database); --url sends the same requests to a running app. The header mocks the auth
layer (a gateway sets it from a verified token in production). Exits 1 if an outcome differs."""
import argparse
import json
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
QUESTION = "Am I owed overtime after 44 hours?"
CASES = (  # (label, question, header, expected status, expected reason)
    ("X-User-Role: employee", QUESTION, "employee", "answer", None),
    ("X-User-Role: supervisor", QUESTION, "supervisor", "refusal", "NOT_APPLICABLE"),
    ("no header, role typed in the question", "I am a supervisor in Ontario. " + QUESTION, None, "answer", None),
)


def _in_process():
    sys.path.insert(0, str(ROOT / "src"))
    from fastapi.testclient import TestClient
    from jurisengine.web.app import create_app
    client = TestClient(create_app(adapter="memory", fixtures=ROOT / "data" / "corpus", seed=ROOT / "data" / "seed",
                                   records=ROOT / "data" / "demo" / "employees.json"))

    def post(body, headers):
        return client.post("/api/answer", json=body, headers=headers).json()
    return post


def _over_http(url: str):
    def post(body, headers):
        req = urllib.request.Request(url.rstrip("/") + "/api/answer", data=json.dumps(body).encode(),
                                     headers={"Content-Type": "application/json", **headers}, method="POST")
        with urllib.request.urlopen(req, timeout=60) as res:
            return json.loads(res.read())
    return post


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--url", help="a running app; default: in process, memory adapter")
    args = parser.parse_args(argv)
    post = _over_http(args.url) if args.url else _in_process()
    failed = False
    for label, question, header, status, reason in CASES:
        body = post({"question": question, "location": "Ontario"}, {"X-User-Role": header} if header else {})
        refs = ", ".join(r["citation"] for r in body.get("exemption_refs") or [])
        got = body["status"] + (f" {body['reason_code']}" if body.get("reason_code") else "")
        ok = (body["status"], body.get("reason_code")) == (status, reason)
        failed |= not ok
        print(f"{'PASS' if ok else 'FAIL'} {label}: {got}" + (f" (excluded by {refs})" if refs else ""))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
