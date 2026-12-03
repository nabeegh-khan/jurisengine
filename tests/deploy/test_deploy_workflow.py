"""DESIGN 5.12 step 3, test 5: the deploy workflow, read as text (no YAML parser is a dependency).
It deploys only a commit the `ci` workflow passed on a push to `main` that is still main's head,
or a named commit with such a run; least privilege; pinned actions; secrets in one job; the
build output scanned before the deploy; the public URL checked after it."""
import re

import pytest

from shipped import ROOT

TEXT = (ROOT / ".github" / "workflows" / "deploy.yml").read_text(encoding="utf-8")
LINES = TEXT.splitlines()


def top_block(key: str) -> list[str]:
    """The lines of a top-level key, from its line to the next top-level key."""
    start = next(i for i, line in enumerate(LINES) if line.startswith(f"{key}:"))
    end = next((i for i in range(start + 1, len(LINES)) if re.match(r"\S", LINES[i])), len(LINES))
    return LINES[start:end]


def job_block(job: str) -> list[str]:
    jobs = top_block("jobs")
    start = next(i for i, line in enumerate(jobs) if line == f"  {job}:")
    end = next((i for i in range(start + 1, len(jobs)) if re.match(r"  \S", jobs[i])), len(jobs))
    return jobs[start:end]


def steps(job: str) -> list[str]:
    """Each step of a job as one text block."""
    found, current = [], None
    for line in job_block(job):
        if line.startswith("      - "):
            if current is not None:
                found.append("\n".join(current))
            current = [line]
        elif current is not None:
            current.append(line)
    if current is not None:
        found.append("\n".join(current))
    return found


def step_index(job: str, needle: str) -> int:
    matches = [i for i, step in enumerate(steps(job)) if needle in step]
    assert len(matches) == 1, f"{needle!r}: {len(matches)} steps"
    return matches[0]


def run_blocks() -> list[str]:
    """The shell of every `run:` key, one string each (a one-line value or a `|` block)."""
    found = []
    for i, line in enumerate(LINES):
        match = re.match(r"^(\s*)(?:- )?run: ?(.*)$", line)
        if not match:
            continue
        indent, value = len(match.group(1)), match.group(2)
        if value not in ("|", ">", "|-", ">-"):
            found.append(value)
            continue
        body = []
        for following in LINES[i + 1:]:
            if following.strip() and len(following) - len(following.lstrip()) <= indent:
                break
            body.append(following)
        found.append("\n".join(body))
    return found


def gate_condition() -> str:
    """The gate job's `if:` expression, its folded lines joined by spaces."""
    block = job_block("gate")
    start = block.index("    if: >-")
    lines = []
    for line in block[start + 1:]:
        if not line.startswith("      "):
            break
        lines.append(line.strip())
    return " ".join(lines)


def test_no_expression_is_expanded_inside_a_run_block():
    """Values reach the shell through `env:` only, so an input such as `ref` is never pasted into
    a script (GitHub's script-injection guidance)."""
    blocks = run_blocks()
    assert blocks
    assert [block for block in blocks if "${{" in block] == []


def test_the_automatic_conditions_are_joined_only_by_and():
    condition = gate_condition()
    manual, automatic = condition.split(" || ", 1)
    assert manual == "(github.event_name == 'workflow_dispatch' && github.ref == 'refs/heads/main')"
    assert automatic.startswith("(") and automatic.endswith(")")
    parts = automatic[1:-1].split(" && ")
    assert len(parts) == 4, parts
    for part in parts:
        assert "||" not in part and "(" not in part, part


def test_every_refusal_ends_in_a_non_zero_exit():
    """In a run block, an `::error::` line is followed by `exit` with a non-zero code."""
    for block in run_blocks():
        lines = [line.strip() for line in block.splitlines() if line.strip()]
        for i, line in enumerate(lines):
            if "::error::" in line:
                assert i + 1 < len(lines) and re.fullmatch(r"exit [1-9]\d*", lines[i + 1]), block


def test_the_triggers_are_ci_completing_on_main_and_a_manual_run():
    on = "\n".join(top_block("on"))
    triggers = re.findall(r"^  (\w+):", on, flags=re.M)
    assert triggers == ["workflow_run", "workflow_dispatch"]
    assert "    workflows: [ci]" in on and "    types: [completed]" in on and "    branches: [main]" in on
    assert re.search(r"      ref:\n(?:        .*\n)*?        required: true", on + "\n")
    for forbidden in ("pull_request", "pull_request_target", "push:"):
        assert forbidden not in on


def test_the_triggering_workflow_is_named_ci():
    ci = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    assert re.search(r"^name: ci$", ci, flags=re.M)


def test_the_gate_job_condition_names_the_four_run_conditions():
    condition = gate_condition()
    for part in ("github.event.workflow_run.conclusion == 'success'",
                 "github.event.workflow_run.event == 'push'",
                 "github.event.workflow_run.head_branch == 'main'",
                 "github.event.workflow_run.head_repository.full_name == github.repository"):
        assert part in condition, part


def test_the_gate_step_hands_the_event_to_the_gate_script_through_env():
    """The decisions themselves are tested as behaviour in test_gate.py."""
    decide = steps("gate")[step_index("gate", "scripts/deploy/gate.py")]
    for line in ("GH_TOKEN: ${{ github.token }}",
                 "RUN_CONCLUSION: ${{ github.event.workflow_run.conclusion }}",
                 "RUN_EVENT: ${{ github.event.workflow_run.event }}",
                 "RUN_HEAD_BRANCH: ${{ github.event.workflow_run.head_branch }}",
                 "RUN_HEAD_REPOSITORY: ${{ github.event.workflow_run.head_repository.full_name }}",
                 "RUN_HEAD_SHA: ${{ github.event.workflow_run.head_sha }}",
                 "REF: ${{ inputs.ref }}"):
        assert f"          {line}" in decide.splitlines(), line
    assert re.search(r"^        id: decide$", decide, flags=re.M)
    assert re.search(r"^        run: python scripts/deploy/gate\.py$", decide, flags=re.M)
    outputs = "\n".join(job_key_block("gate", "outputs"))
    assert "      sha: ${{ steps.decide.outputs.sha }}" in outputs.splitlines()


def test_the_token_has_no_permission_at_the_top_and_read_only_in_the_jobs():
    assert "permissions: {}" in LINES
    granted = []
    for job in ("gate", "deploy"):
        block = job_block(job)
        start = block.index("    permissions:")
        for line in block[start + 1:]:
            if not line.startswith("      ") or line.startswith("      - "):
                break
            granted.append((job, line.strip()))
    assert granted == [("gate", "actions: read"), ("gate", "contents: read"), ("deploy", "contents: read")]
    assert sum(line.strip().startswith("permissions:") for line in LINES) == 3


def test_every_action_is_pinned_to_a_commit_with_its_version():
    uses = [line.strip() for line in LINES if line.strip().startswith(("uses:", "- uses:"))]
    assert uses
    for line in uses:
        assert re.fullmatch(r"(- )?uses: [\w.-]+/[\w.-]+@[0-9a-f]{40} # v\d+(\.\d+)*", line), line


def test_secrets_are_used_only_in_the_deploy_job():
    deploy = job_block("deploy")
    outside = [line for line in LINES if "secrets." in line and line not in deploy]
    assert outside == []
    assert any("secrets.VERCEL_TOKEN" in line for line in deploy)
    assert not [line for line in LINES if "echo" in line and "VERCEL_" in line]


def test_the_host_token_is_given_only_to_the_pull_and_the_deploy():
    """Not to the build, which installs third-party packages: a prebuilt build reads the pulled
    settings and needs no token (`vercel build --help`, CLI 65.15.0, and a local build with no
    token and an empty global config, 13 Nov 2026)."""
    holders = [step for step in steps("deploy") if "VERCEL_TOKEN" in step]
    assert len(holders) == 2
    assert "vercel pull --yes --environment=production" in holders[0]
    assert "vercel deploy --prebuilt --prod" in holders[1]
    build = steps("deploy")[step_index("deploy", "vercel build --prod")]
    assert "--token" not in build and "secrets." not in build
    assert "VERCEL_TOKEN" not in "\n".join(job_key_block("deploy", "env"))


def test_the_checkout_is_the_gates_commit_without_stored_credentials():
    checkout = steps("deploy")[step_index("deploy", "ref: ${{ needs.gate.outputs.sha }}")]
    assert "ref: ${{ needs.gate.outputs.sha }}" in checkout
    assert "persist-credentials: false" in checkout


def test_the_gate_checks_out_only_its_scripts_from_the_workflows_own_commit():
    """Never the commit being judged: the gate runs the code its workflow file came with."""
    checkout = steps("gate")[step_index("gate", "actions/checkout@")]
    assert "          ref: ${{ github.sha }}" in checkout.splitlines()
    assert "          persist-credentials: false" in checkout.splitlines()
    assert re.search(r"^          sparse-checkout: scripts/deploy$", checkout, flags=re.M)
    assert "head_sha" not in checkout and "inputs.ref" not in checkout


def test_the_cli_is_pinned():
    assert re.search(r"npm install --global vercel@\d+\.\d+\.\d+\b", TEXT)
    assert "vercel@latest" not in TEXT and "npx" not in TEXT


def test_the_steps_run_in_order():
    order = ["deployed_commit.txt", "npm install --global vercel@", "vercel pull --yes --environment=production",
             "-name '.env*'", "vercel build --prod", "scripts/deploy/scan_output.py",
             "vercel deploy --prebuilt --prod", "scripts/deploy/check_version.py",
             "scripts/deploy/check_database.py", "Smoke run (DESIGN 5.12 step 4)"]
    indices = [step_index("deploy", needle) for needle in order]
    assert indices == sorted(indices), list(zip(order, indices))


def test_the_version_check_reads_the_public_url_variable_and_wants_yul1():
    check = steps("deploy")[step_index("deploy", "scripts/deploy/check_version.py")]
    assert "          DEPLOY_URL: ${{ vars.DEPLOY_URL }}" in check.splitlines() and "yul1" in check


def test_the_database_check_reads_the_public_url_variable_after_the_version_check():
    """DESIGN 5.12 "Database check" (#142): a route that reads the database must answer."""
    check = steps("deploy")[step_index("deploy", "scripts/deploy/check_database.py")]
    assert "          DEPLOY_URL: ${{ vars.DEPLOY_URL }}" in check.splitlines()
    runs = [line.strip() for line in check.splitlines() if line.strip().startswith("run:")]
    assert runs == ['run: python post-deploy-checks/scripts/deploy/check_database.py "$DEPLOY_URL"']
    version = step_index("deploy", "scripts/deploy/check_version.py")
    assert step_index("deploy", "scripts/deploy/check_database.py") > version


def test_the_database_check_runs_from_the_workflows_own_commit():
    """A rollback deploys an older commit that may lack the script (verifier pass 2 on #146): the
    check comes from the workflow's own commit, as the gate's scripts do, checked out after the
    deploy so it is never in the build."""
    deploy = steps("deploy")
    index = step_index("deploy", "path: post-deploy-checks")
    checkout = deploy[index].splitlines()
    assert "actions/checkout@" in deploy[index]
    assert "          ref: ${{ github.sha }}" in checkout
    assert "          persist-credentials: false" in checkout
    assert "          sparse-checkout: scripts/deploy" in checkout
    assert step_index("deploy", "vercel deploy --prebuilt --prod") < index
    assert index + 1 == step_index("deploy", "scripts/deploy/check_database.py")


@pytest.mark.parametrize("needle", ["scripts/deploy/check_version.py", "path: post-deploy-checks",
                                    "scripts/deploy/check_database.py"])
def test_a_post_deploy_check_always_runs_and_its_failure_fails_the_job(needle):
    step = steps("deploy")[step_index("deploy", needle)]
    assert not re.search(r"^\s+(?:- )?if:", step, flags=re.M), step
    assert "continue-on-error" not in step


def test_the_public_url_variable_is_checked_by_the_gate_and_reaches_steps_through_env_only():
    decide = steps("gate")[step_index("gate", "scripts/deploy/gate.py")]
    assert "          DEPLOY_URL: ${{ vars.DEPLOY_URL }}" in decide.splitlines()
    uses = [line for line in LINES if "vars.DEPLOY_URL" in line]
    assert uses and all(line == "          DEPLOY_URL: ${{ vars.DEPLOY_URL }}" for line in uses), uses
    assert len(uses) == 3  # the gate, the version check and the database check


def job_key_block(job: str, key: str) -> list[str]:
    """The lines of a job-level key, from its line to the job's next key."""
    block = job_block(job)
    start = next(i for i, line in enumerate(block) if line.startswith(f"    {key}:"))
    end = next((i for i in range(start + 1, len(block)) if re.match(r"    \S", block[i])), len(block))
    return block[start:end]


def test_deploys_are_serialised_and_a_running_one_is_never_cancelled():
    """On the deploy job only: a run whose gate refuses never enters the group, so it cannot
    replace a pending deploy of a commit the gate passed (GitHub workflow syntax,
    `jobs.<job_id>.concurrency`, read 13 Nov 2026)."""
    assert not [line for line in LINES if line.startswith("concurrency:")]
    assert not [line for line in job_block("gate") if "concurrency" in line]
    concurrency = "\n".join(job_key_block("deploy", "concurrency"))
    assert re.search(r"^      group: \S+$", concurrency, flags=re.M)
    assert "      cancel-in-progress: false" in concurrency
    assert "cancel-in-progress: true" not in TEXT
    assert TEXT.count("concurrency:") == 1


def test_a_manual_run_is_gated_only_from_main():
    """A manual run takes its deploy.yml and gate.py from the branch it is started on, so a run
    started from any other branch could deploy with an untested gate (DESIGN 5.12: the manual
    path cannot put untested code live; review of #101)."""
    manual = gate_condition().split(" || ", 1)[0]
    assert "github.ref == 'refs/heads/main'" in manual
    assert " && " in manual


def test_no_plain_step_name_holds_a_colon_and_space():
    """A plain YAML value may not contain ': ' (the file would not load at all); the first uv step
    name quoted the error line with one, and only a real YAML parse caught it (13 Nov 2026)."""
    names = [line.split("name:", 1)[1].strip() for line in LINES if line.strip().startswith(("name:", "- name:"))]
    assert names
    bad = [name for name in names if ": " in name and not name.startswith(("'", '"'))]
    assert bad == []


def test_uv_is_installed_pinned_and_uncached_before_the_build():
    """The host's Python builder needs uv on the runner: run 43540690248 (ref 1252ea0, CLI 65.15.0)
    failed at the build with "Error: [UV_ERROR] uv is required but was not found in PATH."
    (task JE_13nov_eve, 8:35pm). The uv version is pinned, and the cache is off because this job
    holds the host token on a workflow_run event."""
    uv = steps("deploy")[step_index("deploy", "astral-sh/setup-uv@")]
    assert re.search(r'^          version: "\d+\.\d+\.\d+"$', uv, flags=re.M)
    assert 'enable-cache: "false"' in uv
    assert re.search(r'^          checksum: "[0-9a-f]{64}"$', uv, flags=re.M)  # the release's published sha256
    assert "VERCEL_TOKEN" not in uv and "${{" not in uv
    # either input would set UV_PYTHON or a virtual environment and could change the build's Python
    assert "python-version" not in uv and "activate-environment" not in uv
    assert step_index("deploy", "actions/setup-python@") < step_index("deploy", "astral-sh/setup-uv@") \
        < step_index("deploy", "vercel build --prod")
