"""DESIGN 5.12 step 3, test 7: after the deploy, the public URL must report the commit just
deployed and the function region `yul1`, so a pass is never the previous deployment answering.
A failure names `vercel promote` (DESIGN 5.12 "Rollback")."""
import http.client
import subprocess
import sys

import check_version
import pytest
from check_version import main, run
from shipped import ROOT

SHA = "0123456789abcdef0123456789abcdef01234567"
OLD = "fedcba9876543210fedcba9876543210fedcba98"
URL = "https://demo.example.invalid"


def _fetch(*answers):
    calls = []

    def fetch(url, timeout):
        calls.append(url)
        answer = answers[min(len(calls), len(answers)) - 1]
        if isinstance(answer, Exception):
            raise answer
        return answer
    return fetch, calls


def test_it_passes_when_the_url_reports_this_commit_from_yul1():
    fetch, calls = _fetch({"commit": SHA, "region": "yul1"})
    ok, messages = run(URL, SHA, "yul1", tries=3, wait=0, fetch=fetch, sleep=lambda s: None)
    assert ok and calls == [URL + "/api/version"]


def test_another_commit_fails_and_names_vercel_promote():
    fetch, calls = _fetch({"commit": OLD, "region": "yul1"})
    ok, messages = run(URL, SHA, "yul1", tries=2, wait=0, fetch=fetch, sleep=lambda s: None)
    text = "\n".join(messages)
    assert not ok and len(calls) == 2
    assert "vercel promote" in text and OLD in text and SHA in text


def test_another_region_fails():
    fetch, _ = _fetch({"commit": SHA, "region": "iad1"})
    ok, messages = run(URL, SHA, "yul1", tries=1, wait=0, fetch=fetch, sleep=lambda s: None)
    assert not ok and "iad1" in "\n".join(messages)


def test_it_retries_until_the_new_deployment_answers():
    fetch, calls = _fetch(OSError("not yet"), {"commit": OLD, "region": "yul1"}, {"commit": SHA, "region": "yul1"})
    ok, _ = run(URL, SHA, "yul1", tries=5, wait=0, fetch=fetch, sleep=lambda s: None)
    assert ok and len(calls) == 3


def test_a_url_that_never_answers_fails_after_its_tries():
    fetch, calls = _fetch(OSError("refused"))
    ok, messages = run(URL, SHA, "yul1", tries=3, wait=0, fetch=fetch, sleep=lambda s: None)
    assert not ok and len(calls) == 3 and "vercel promote" in "\n".join(messages)


def test_a_trailing_slash_in_the_url_is_dropped():
    fetch, calls = _fetch({"commit": SHA, "region": "yul1"})
    run(URL + "/", SHA, "yul1", tries=1, wait=0, fetch=fetch, sleep=lambda s: None)
    assert calls == [URL + "/api/version"]


def test_the_command_refuses_a_url_that_is_not_https(capsys):
    assert main(["http://demo.example.invalid", SHA, "yul1"]) == 2


class FakeResponse:
    """What `urllib.request.urlopen` returns (after following any redirect)."""

    def __init__(self, body: bytes = b"", error: Exception | None = None):
        self.body, self.error = body, error

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def read(self):
        if self.error:
            raise self.error
        return self.body


ANSWERS = {
    "json-list": FakeResponse(b'["' + SHA.encode() + b'", "yul1"]'),
    "json-null": FakeResponse(b"null"),
    "not-json": FakeResponse(b"service starting"),
    "redirect-to-html": FakeResponse(b"<!doctype html><html><body>Log in</body></html>"),
    "not-utf8": FakeResponse(b"\xff\xfe{"),
    "incomplete-read": FakeResponse(error=http.client.IncompleteRead(b'{"commit": "', 40)),
    "bad-status-line": FakeResponse(error=http.client.BadStatusLine("garbage")),
}


@pytest.mark.parametrize("name", list(ANSWERS))
def test_a_body_that_is_not_a_version_object_fails_with_the_promote_message(monkeypatch, capsys, name):
    """Through the real fetch: every failure is exit 1 and names `vercel promote`, never a traceback."""
    monkeypatch.setattr(check_version.urllib.request, "urlopen", lambda request, timeout: ANSWERS[name])
    assert main([URL, SHA, "yul1", "--tries", "2", "--wait", "0"]) == 1
    printed = capsys.readouterr().out
    assert "vercel promote" in printed and "no version answer from the public URL" in printed


def test_the_real_fetch_passes_a_version_object(monkeypatch):
    body = ('{"commit": "%s", "region": "yul1"}' % SHA).encode()
    monkeypatch.setattr(check_version.urllib.request, "urlopen", lambda request, timeout: FakeResponse(body))
    assert main([URL, SHA, "yul1", "--tries", "1", "--wait", "0"]) == 0


def test_the_command_fails_on_an_unreachable_url():
    script = ROOT / "scripts" / "deploy" / "check_version.py"
    out = subprocess.run([sys.executable, "-I", "-S", str(script), "https://127.0.0.1:1", SHA, "yul1",
                          "--tries", "1", "--wait", "0"], capture_output=True, text=True, timeout=60)
    assert out.returncode == 1 and "vercel promote" in out.stdout + out.stderr
