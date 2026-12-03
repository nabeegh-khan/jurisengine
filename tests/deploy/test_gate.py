"""DESIGN 5.12 step 3, test 8: the deploy gate's decisions as behaviour (`scripts/deploy/gate.py`).
An automatic run deploys only a successful push-triggered `ci` run on `main` of this repository
whose commit is still the head of `main`; a manual run only a full commit hash with such a run.
The API is a fake: each test states what GitHub answers."""
import os
import subprocess
import sys

import pytest

from gate import decide, main
from shipped import ROOT

REPO = "owner/jurisdiction-rag"
SHA = "0123456789abcdef0123456789abcdef01234567"
NEWER = "fedcba9876543210fedcba9876543210fedcba98"


DEPLOY_URL = "https://demo.example.invalid"


def automatic(**changes) -> dict[str, str]:
    env = {"GITHUB_EVENT_NAME": "workflow_run", "GITHUB_REPOSITORY": REPO, "RUN_CONCLUSION": "success",
           "RUN_EVENT": "push", "RUN_HEAD_BRANCH": "main", "RUN_HEAD_REPOSITORY": REPO, "RUN_HEAD_SHA": SHA,
           "DEPLOY_URL": DEPLOY_URL}
    return {**env, **changes}


def manual(ref: str, **changes) -> dict[str, str]:
    env = {"GITHUB_EVENT_NAME": "workflow_dispatch", "GITHUB_REPOSITORY": REPO, "REF": ref,
           "DEPLOY_URL": DEPLOY_URL}
    return {**env, **changes}


def green_run(sha: str = SHA, **changes) -> dict:
    run = {"head_sha": sha, "event": "push", "head_branch": "main", "conclusion": "success",
           "head_repository": {"full_name": REPO}}
    return {**run, **changes}


class FakeApi:
    def __init__(self, main_head: str = SHA, runs: list[dict] | None = None):
        self.main_head, self.runs, self.paths = main_head, runs or [], []

    def __call__(self, path: str) -> dict:
        self.paths.append(path)
        if path == f"repos/{REPO}/git/ref/heads/main":
            return {"object": {"sha": self.main_head}}
        if path.startswith(f"repos/{REPO}/actions/workflows/ci.yml/runs?"):
            return {"workflow_runs": self.runs}
        raise AssertionError(f"unexpected API path {path}")


def test_an_automatic_run_of_the_head_of_main_is_deployed():
    decision = decide(automatic(), FakeApi(main_head=SHA))
    assert decision.sha == SHA and decision.code == 0


@pytest.mark.parametrize("changes", [
    {"RUN_HEAD_REPOSITORY": "fork/jurisdiction-rag"},
    {"RUN_EVENT": "pull_request"},
    {"RUN_HEAD_BRANCH": "feature"},
    {"RUN_CONCLUSION": "failure"},
], ids=["fork", "pull-request", "not-main", "failed"])
def test_an_automatic_run_that_is_not_a_green_push_to_main_here_is_refused(changes):
    api = FakeApi(main_head=SHA)
    decision = decide(automatic(**changes), api)
    assert decision.sha is None and decision.code != 0 and decision.message.startswith("::error::")
    assert api.paths == []


def test_a_stale_commit_is_not_deployed_and_the_run_stays_green():
    """main has moved on: the newer commit's own run deploys it, so this is no failure."""
    decision = decide(automatic(), FakeApi(main_head=NEWER))
    assert decision.sha is None and decision.code == 0 and decision.message.startswith("::notice::")


@pytest.mark.parametrize("ref", ["", SHA[:7], SHA[:39], SHA + "0", SHA.upper(), "g" * 40, f" {SHA}",
                                 f"{SHA}\n", "main"],
                         ids=["empty", "short", "39", "41", "upper", "not-hex", "space", "newline", "branch"])
def test_a_manual_ref_that_is_not_a_full_lower_case_hash_is_refused_before_any_call(ref):
    api = FakeApi(runs=[green_run(ref)])
    decision = decide(manual(ref), api)
    assert decision.sha is None and decision.code != 0 and decision.message.startswith("::error::")
    assert api.paths == []


@pytest.mark.parametrize("runs", [
    [],
    [green_run(NEWER)],
    [green_run(event="pull_request")],
    [green_run(head_branch="feature")],
    [green_run(conclusion="failure")],
    [green_run(head_repository={"full_name": "fork/jurisdiction-rag"})],
], ids=["no-run", "other-commit", "pull-request", "not-main", "failed", "fork"])
def test_a_manual_ref_with_no_green_push_run_on_main_is_refused(runs):
    decision = decide(manual(SHA), FakeApi(runs=runs))
    assert decision.sha is None and decision.code != 0 and decision.message.startswith("::error::")


def test_a_manual_ref_with_a_green_push_run_on_main_is_deployed():
    api = FakeApi(runs=[green_run(NEWER), green_run(SHA)])
    decision = decide(manual(SHA), api)
    assert decision.sha == SHA and decision.code == 0
    query = api.paths[0].split("?", 1)[1]
    for part in ("branch=main", "event=push", "status=success", f"head_sha={SHA}"):
        assert part in query.split("&"), part


def test_another_event_is_refused():
    decision = decide({"GITHUB_EVENT_NAME": "push", "GITHUB_REPOSITORY": REPO, "DEPLOY_URL": DEPLOY_URL},
                      FakeApi())
    assert decision.sha is None and decision.code != 0


BAD_URLS = [None, "", "   ", "http://demo.example.invalid", "demo.example.invalid", "https://",
            "https:// demo.example.invalid", "https://demo.example.invalid/ x", "ftp://demo.example.invalid"]
BAD_IDS = ["unset", "empty", "blank", "http", "no-scheme", "no-host", "space-host", "space-path", "ftp"]


def _without_url(env: dict[str, str], url: str | None) -> dict[str, str]:
    env = dict(env)
    if url is None:
        del env["DEPLOY_URL"]
    else:
        env["DEPLOY_URL"] = url
    return env


@pytest.mark.parametrize("url", BAD_URLS, ids=BAD_IDS)
@pytest.mark.parametrize("env", [automatic(), manual(SHA)], ids=["automatic", "manual"])
def test_a_missing_or_non_https_deploy_url_is_refused_before_anything_else(env, url):
    """Found before the build, not after the production deploy; the message names the variable."""
    api = FakeApi(main_head=SHA, runs=[green_run(SHA)])
    decision = decide(_without_url(env, url), api)
    assert decision.sha is None and decision.code != 0 and decision.message.startswith("::error::")
    assert "repository variable DEPLOY_URL" in decision.message
    assert api.paths == []


def test_a_stale_commit_with_no_deploy_url_still_fails():
    """A missing variable is a setup fault on every run, not only on the run that would deploy."""
    decision = decide(_without_url(automatic(), ""), FakeApi(main_head=NEWER))
    assert decision.code != 0 and "DEPLOY_URL" in decision.message


def test_an_https_deploy_url_with_a_trailing_slash_passes():
    decision = decide(automatic(DEPLOY_URL=DEPLOY_URL + "/"), FakeApi(main_head=SHA))
    assert decision.sha == SHA


def test_main_writes_the_sha_only_when_it_deploys(tmp_path, capsys):
    output = tmp_path / "out"
    output.write_text("", encoding="utf-8")
    assert main({**automatic(), "GITHUB_OUTPUT": str(output)}, FakeApi(main_head=SHA)) == 0
    assert output.read_text(encoding="utf-8") == f"sha={SHA}\n"
    output.write_text("", encoding="utf-8")
    assert main({**automatic(), "GITHUB_OUTPUT": str(output)}, FakeApi(main_head=NEWER)) == 0
    assert output.read_text(encoding="utf-8") == ""
    assert main({**manual("abc"), "GITHUB_OUTPUT": str(output)}, FakeApi()) != 0
    assert output.read_text(encoding="utf-8") == ""
    assert "::error::" in capsys.readouterr().out


def test_the_script_refuses_with_the_standard_library_alone(tmp_path):
    """-S: no site-packages; a malformed ref is refused before the API is called."""
    output = tmp_path / "out"
    output.write_text("", encoding="utf-8")
    script = ROOT / "scripts" / "deploy" / "gate.py"
    env = {**os.environ, **manual("abc"), "GITHUB_OUTPUT": str(output)}  # the event values override CI's own
    out = subprocess.run([sys.executable, "-I", "-S", str(script)], env=env, capture_output=True, text=True,
                         timeout=60)
    assert out.returncode == 1 and "::error::" in out.stdout and output.read_text(encoding="utf-8") == ""
