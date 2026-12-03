"""DESIGN 5.12 "Database check" (#142): after the version check, a route that reads the database
must answer. `GET /api/trace/<an ID never issued>` passes only on 404 "unknown trace"; a 503 (the
database unreachable or refusing the app role, as on 14 Nov 2026), any other status, another body
or no answer fails the deploy job with a message naming the database variable, never a value."""
import http.client
import io
from email.message import Message
import subprocess
import sys
import urllib.error

import check_database
import pytest
from check_database import PROBE_ID, main, run, verdict
from shipped import ROOT

URL = "https://demo.example.invalid"
ENDPOINT = URL + "/api/trace/" + PROBE_ID
UNKNOWN = (404, b'{"detail":"unknown trace"}')
UNAVAILABLE = (503, b'{"detail":"service unavailable"}')


def _fetch(*answers):
    calls = []

    def fetch(url, timeout):
        calls.append(url)
        answer = answers[min(len(calls), len(answers)) - 1]
        if isinstance(answer, Exception):
            raise answer
        return answer
    return fetch, calls


def _sleeps():
    waited = []
    return waited, waited.append


def test_the_probe_id_passes_the_routes_id_check():
    from jurisengine.service.trace_store import is_trace_id
    assert is_trace_id(PROBE_ID)


def test_the_probe_id_is_version_4_with_every_random_bit_zero():
    import uuid
    probe = uuid.UUID(PROBE_ID)
    assert probe.version == 4 and probe.variant == uuid.RFC_4122
    assert probe.int & ~((0xF << 76) | (0x3 << 62)) == 0


def test_a_malformed_url_fails_with_the_hint_not_a_traceback(capsys):
    assert main(["https://demo.example.invalid:abc", "--tries", "1", "--wait", "0"]) == 1
    assert "JRAG_DATABASE_URL" in capsys.readouterr().out


def test_unknown_trace_passes_after_one_call_to_the_trace_route():
    fetch, calls = _fetch(UNKNOWN)
    ok, messages = run(URL, tries=3, wait=0, fetch=fetch, sleep=lambda s: None)
    assert ok and calls == [ENDPOINT]
    assert "database" in "\n".join(messages)


def test_a_503_fails_after_every_try_and_names_the_database_variable():
    fetch, calls = _fetch(UNAVAILABLE)
    waited, sleep = _sleeps()
    ok, messages = run(URL, tries=3, wait=7, fetch=fetch, sleep=sleep)
    text = "\n".join(messages)
    assert not ok and calls == [ENDPOINT] * 3 and waited == [7, 7]
    assert "503" in text and "JRAG_DATABASE_URL" in text and "password" in text
    assert "vercel promote" not in text


def test_a_503_then_unknown_trace_passes_on_the_retry():
    fetch, calls = _fetch(UNAVAILABLE, UNKNOWN)
    waited, sleep = _sleeps()
    ok, _ = run(URL, tries=3, wait=5, fetch=fetch, sleep=sleep)
    assert ok and len(calls) == 2 and waited == [5]


@pytest.mark.parametrize("status, body", [
    (200, b'{"trace_id": "x"}'),
    (500, b"Internal Server Error"),
    (422, b'{"detail":"not a trace id"}'),
    (429, b"Too Many Requests"),
    (404, b'{"detail":"unknown record"}'),
    (404, b"<!doctype html><html><body>Not Found</body></html>"),
    (404, b'["unknown trace"]'),
    (404, b"\xff\xfe"),
])
def test_anything_but_404_unknown_trace_fails(status, body):
    assert verdict(status, body) is not None
    fetch, calls = _fetch((status, body))
    ok, messages = run(URL, tries=2, wait=0, fetch=fetch, sleep=lambda s: None)
    assert not ok and len(calls) == 2 and str(status) in "\n".join(messages)


def test_the_expected_answer_is_the_only_pass():
    assert verdict(*UNKNOWN) is None
    assert verdict(404, b'{"detail": "unknown trace"}') is None  # JSON spacing does not matter


def test_no_answer_fails_after_its_tries():
    fetch, calls = _fetch(OSError("refused"))
    ok, messages = run(URL, tries=3, wait=0, fetch=fetch, sleep=lambda s: None)
    text = "\n".join(messages)
    assert not ok and len(calls) == 3 and "OSError" in text and "JRAG_DATABASE_URL" in text


def test_a_long_body_is_cut_in_the_message():
    fetch, _ = _fetch((500, b"x" * 5000))
    ok, messages = run(URL, tries=1, wait=0, fetch=fetch, sleep=lambda s: None)
    assert not ok and messages and max(len(line) for line in messages) < 600


def test_each_try_waits_20_seconds_for_an_answer():
    """Longer than the app's own 10 s connect timeout, so a hanging pooler shows as the app's 503."""
    seen = []

    def fetch(url, timeout):
        seen.append(timeout)
        return UNKNOWN
    run(URL, tries=1, wait=0, fetch=fetch, sleep=lambda s: None)
    assert seen == [20.0]


def test_the_real_fetch_passes_its_timeout_to_urlopen(monkeypatch):
    seen = []

    def urlopen(request, timeout):
        seen.append(timeout)
        raise http_error(*UNKNOWN)
    monkeypatch.setattr(check_database.urllib.request, "urlopen", urlopen)
    assert check_database.fetch_answer(ENDPOINT, 20.0) == UNKNOWN and seen == [20.0]


def test_a_trailing_slash_in_the_url_is_dropped():
    fetch, calls = _fetch(UNKNOWN)
    run(URL + "/", tries=1, wait=0, fetch=fetch, sleep=lambda s: None)
    assert calls == [ENDPOINT]


def test_the_command_refuses_a_url_that_is_not_https():
    assert main(["http://demo.example.invalid"]) == 2


def test_the_defaults_are_three_tries_ten_seconds_apart(monkeypatch):
    seen = {}

    def fake_run(url, tries, wait, **kwargs):
        seen.update(url=url, tries=tries, wait=wait)
        return True, ["ok"]
    monkeypatch.setattr(check_database, "run", fake_run)
    assert main([URL]) == 0 and seen == {"url": URL, "tries": 3, "wait": 10.0}


class FakeResponse:
    """What `urllib.request.urlopen` returns for a 2xx answer."""

    def __init__(self, status=200, body=b"", error=None):
        self.status, self.body, self.error = status, body, error

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def read(self):
        if self.error:
            raise self.error
        return self.body


def http_error(status, body):
    return urllib.error.HTTPError(ENDPOINT, status, "status", Message(), io.BytesIO(body))


def opener(answer):
    def urlopen(request, timeout):
        assert request.full_url == ENDPOINT and request.get_method() == "GET"
        if isinstance(answer, Exception):
            raise answer
        return answer
    return urlopen


def test_the_real_fetch_passes_a_404_unknown_trace(monkeypatch):
    monkeypatch.setattr(check_database.urllib.request, "urlopen", opener(http_error(*UNKNOWN)))
    assert main([URL, "--tries", "1", "--wait", "0"]) == 0


@pytest.mark.parametrize("make", [
    lambda: http_error(*UNAVAILABLE),
    lambda: FakeResponse(200, b'{"trace_id": "x"}'),
    lambda: FakeResponse(200, error=http.client.IncompleteRead(b"{", 10)),
    lambda: urllib.error.URLError("refused"),
], ids=["503", "200", "incomplete-read", "url-error"])
def test_the_real_fetch_fails_every_other_answer_without_a_traceback(monkeypatch, capsys, make):
    monkeypatch.setattr(check_database.urllib.request, "urlopen", opener(make()))
    assert main([URL, "--tries", "1", "--wait", "0"]) == 1
    captured = capsys.readouterr()
    assert "JRAG_DATABASE_URL" in captured.out and "Traceback" not in captured.err


def test_the_command_fails_on_an_unreachable_url():
    script = ROOT / "scripts" / "deploy" / "check_database.py"
    out = subprocess.run([sys.executable, "-I", "-S", str(script), "https://127.0.0.1:1",
                          "--tries", "1", "--wait", "0"], capture_output=True, text=True, timeout=60)
    assert out.returncode == 1 and "JRAG_DATABASE_URL" in out.stdout


# Against the deployed app itself (DESIGN 5.12 step 2's entrypoint), with fakes for the database:
# the check passes on the real route's answer and fails on the real 503 of a refused connection.

class _Store:
    def get(self, trace_id):
        raise KeyError(trace_id)


class _Conn:
    closed = broken = False

    def close(self):
        self.closed = True


def _client(connect):
    from fastapi.testclient import TestClient
    from jurisengine.web.deployed import build_app
    return TestClient(build_app(connect=connect, parts=lambda conn: (None, _Store())))


def test_the_check_passes_on_the_deployed_apps_unknown_trace_answer():
    answer = _client(lambda: _Conn()).get("/api/trace/" + PROBE_ID)
    assert answer.status_code == 404 and verdict(answer.status_code, answer.content) is None


def test_the_check_fails_on_the_deployed_apps_answer_when_the_connect_is_refused():
    from jurisengine.dbconnect import DatabaseConnectError

    def refused():
        raise DatabaseConnectError("password authentication failed")
    answer = _client(refused).get("/api/trace/" + PROBE_ID)
    assert answer.status_code == 503 and verdict(answer.status_code, answer.content) is not None
