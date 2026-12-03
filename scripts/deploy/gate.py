"""Decide which commit, if any, the deploy workflow puts live (DESIGN 5.12 "Deploy", step 3).

Automatic (`workflow_run`): only a successful run of `ci` started by a push to `main` of this
repository, and only while its commit is still the head of `main`. Manual (`workflow_dispatch`):
only a full 40-character lower-case commit hash with a successful push-triggered `ci` run on
`main`. Reads the event from the environment (the workflow passes it through `env:`), asks GitHub
through `gh api`, and writes `sha=<commit>` to `$GITHUB_OUTPUT` only when the commit is deployed.
Standard library only.

    python scripts/deploy/gate.py
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import urllib.parse
from collections.abc import Callable, Mapping
from dataclasses import dataclass

Api = Callable[[str], dict]
FULL_HASH = re.compile(r"[0-9a-f]{40}")
RUN_QUERY = "branch=main&event=push&status=success&head_sha={sha}"


@dataclass(frozen=True)
class Decision:
    sha: str | None
    message: str
    code: int


def refuse(message: str) -> Decision:
    return Decision(None, f"::error::{message}", 1)


def gh_api(path: str) -> dict:
    """GET one GitHub API path with the runner's `gh` (it reads GH_TOKEN)."""
    out = subprocess.run(["gh", "api", path], capture_output=True, text=True, check=True, timeout=60)
    return json.loads(out.stdout)


def is_green_push_to_main(run: Mapping, repository: str) -> bool:
    return (run.get("conclusion") == "success" and run.get("event") == "push"
            and run.get("head_branch") == "main"
            and (run.get("head_repository") or {}).get("full_name") == repository)


def automatic_run_problem(env: Mapping[str, str]) -> str | None:
    """Why the triggering `ci` run is not a green push to this repository's `main`, if it is not."""
    run = {"conclusion": env.get("RUN_CONCLUSION"), "event": env.get("RUN_EVENT"),
           "head_branch": env.get("RUN_HEAD_BRANCH"),
           "head_repository": {"full_name": env.get("RUN_HEAD_REPOSITORY")}}
    if is_green_push_to_main(run, env.get("GITHUB_REPOSITORY", "")):
        return None
    return (f"the ci run is not a successful push to main of this repository (conclusion "
            f"{run['conclusion']!r}, event {run['event']!r}, branch {run['head_branch']!r}); not deploying")


def decide_automatic(env: Mapping[str, str], api: Api) -> Decision:
    problem = automatic_run_problem(env)
    if problem:
        return refuse(problem)
    sha, repository = env.get("RUN_HEAD_SHA", ""), env["GITHUB_REPOSITORY"]
    head = api(f"repos/{repository}/git/ref/heads/main")["object"]["sha"]
    if head != sha:
        return Decision(None, f"::notice::main has moved on ({sha} is not its head {head}); not deploying", 0)
    return Decision(sha, f"deploying {sha}, the head of main", 0)


def has_green_push_run(sha: str, repository: str, api: Api) -> bool:
    runs = api(f"repos/{repository}/actions/workflows/ci.yml/runs?{RUN_QUERY.format(sha=sha)}")
    return any(run.get("head_sha") == sha and is_green_push_to_main(run, repository)
               for run in runs.get("workflow_runs", []))


def decide_manual(env: Mapping[str, str], api: Api) -> Decision:
    ref = env.get("REF", "")
    if not FULL_HASH.fullmatch(ref):
        return refuse("ref must be a full 40-character lower-case commit hash")
    if not has_green_push_run(ref, env["GITHUB_REPOSITORY"], api):
        return refuse(f"{ref} has no successful push-triggered ci run on main; refusing to deploy it")
    return Decision(ref, f"deploying {ref} by hand", 0)


def is_public_url(url: str) -> bool:
    """An `https://` URL with a host and no whitespace (the version check reads it after the deploy)."""
    parts = urllib.parse.urlsplit(url)
    return parts.scheme == "https" and bool(parts.hostname) and not any(c.isspace() for c in url)


def decide(env: Mapping[str, str], api: Api) -> Decision:
    if not is_public_url(env.get("DEPLOY_URL", "")):
        return refuse("the repository variable DEPLOY_URL must hold the public https:// URL of the page "
                      "(Settings > Secrets and variables > Actions > Variables); not deploying")
    event = env.get("GITHUB_EVENT_NAME")
    if event == "workflow_run":
        return decide_automatic(env, api)
    if event == "workflow_dispatch":
        return decide_manual(env, api)
    return refuse(f"the deploy runs only on workflow_run or workflow_dispatch, not {event!r}")


def main(env: Mapping[str, str] = os.environ, api: Api = gh_api) -> int:
    decision = decide(env, api)
    print(decision.message)
    if decision.sha:
        with open(env["GITHUB_OUTPUT"], "a", encoding="utf-8") as output:
            output.write(f"sha={decision.sha}\n")
    return decision.code


if __name__ == "__main__":
    sys.exit(main())
