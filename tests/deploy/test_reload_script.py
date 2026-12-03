"""DESIGN 5.12 "Hosted reload" (#177): the owner's reload script is Windows PowerShell 5.1, stops on the
first failed command, never echoes the connection string, and runs the four steps in order; -CheckOnly
runs step 4 alone and -SkipLoad resumes after a committed load (verifier passes 1 and 2 on #193)."""
import re
import shutil
import subprocess

import pytest
from shipped import ROOT

SCRIPT_PATH = ROOT / "scripts" / "reload_hosted.ps1"
SCRIPT = SCRIPT_PATH.read_text(encoding="utf-8")
CODE = [line.strip() for line in SCRIPT.splitlines() if line.strip() and not line.strip().startswith("#")]
NATIVE = re.compile(r"^&\s", re.I)  # every call operator line; PowerShell variables are case-insensitive
CHECK = re.compile(r'^if \(\$LASTEXITCODE -(ne 0|eq 1)\) \{ Write-Host "[^"]+"; exit 1 \}$')
LOAD = "jurisengine.load --fixtures data\\corpus --seed data\\seed"
CHECKS = "jurisengine.checks --database --locales locales --as-of 2026-11-12"
ROLE = "Path('db/app_role.sql')"
PAGE = "scripts\\deploy\\check_prepared.py"


def native(key: str) -> int:
    """The index of the one call operator line that holds `key` (labels and messages never count)."""
    hits = [i for i, line in enumerate(CODE) if NATIVE.match(line) and key in line]
    assert len(hits) == 1, (key, hits)
    return hits[0]


def checks_after(key: str) -> list[str]:
    """The exit-code check lines that follow a call, up to the next non-check line."""
    out = []
    for line in CODE[native(key) + 1:]:
        if not line.startswith("if ($LASTEXITCODE"):
            break
        out.append(line)
    return out


def block(opening: str) -> tuple[int, int]:
    """(first, last) line indexes of the block a line equal to `opening` opens, braces counted."""
    start = CODE.index(opening)
    depth = 0
    for i in range(start, len(CODE)):
        depth += CODE[i].count("{") - CODE[i].count("}")
        if depth == 0:
            return start, i
    raise AssertionError(f"{opening!r} is never closed")


def test_no_bash_chaining():
    assert not any("&&" in line or "||" in line for line in CODE)


def test_every_call_is_checked_and_a_failure_stops_the_script():
    calls = [i for i, line in enumerate(CODE) if NATIVE.match(line)]
    assert len(calls) == 4
    for key in (LOAD, CHECKS, ROLE, PAGE):
        checks = checks_after(key)
        assert checks and all(CHECK.match(line) for line in checks), checks
        assert checks[-1].startswith("if ($LASTEXITCODE -ne 0)"), checks  # any non-zero code stops
    assert not any(re.search(r"\bexit 0\b", line) for line in CODE)


def test_a_stale_exit_code_can_never_pass_a_step():
    # a call that never starts leaves $LASTEXITCODE from the caller's last command (pass 2 on #193, E1)
    for key in (LOAD, CHECKS, ROLE, PAGE):
        assert CODE[native(key) - 1] == "$global:LASTEXITCODE = $null", key
    guard = next(line for line in CODE if "Python not found" in line)
    assert "-PathType Leaf" in guard and '-notlike "*.exe"' in guard and "exit 2" in guard


def test_native_stderr_is_never_fatal_exit_codes_decide():
    # with "Stop", a caller that redirects the script's error stream turns any stderr line into a
    # terminating error, possibly after a committed load (verifier pass 1 on #193, S2)
    assert '$ErrorActionPreference = "Continue"' in CODE
    assert not any(re.search(r'ErrorActionPreference\s*=\s*"Stop"', line, re.I) for line in CODE)


def test_the_connection_string_is_only_tested_never_shown():
    # code lines only: the header comment shows the owner how to set the variable (verifier pass 1, S4)
    code = "\n".join(CODE)
    assert code.count("IsNullOrEmpty($env:JRAG_DATABASE_URL)") == 1
    assert code.lower().count("env:jrag_database_url") == 1
    lowered = code.lower()
    assert not any(s in lowered for s in ("get-childitem env:", "dir env:", "gci env:", "ls env:",
                                           "getenvironmentvariable", "get-item env:", "$env:*"))


def test_the_four_steps_run_in_order():
    assert native(LOAD) < native(CHECKS) < native(ROLE) < native(PAGE)


def test_check_only_runs_the_page_check_alone():
    first, last = block("if (-not $CheckOnly) {")
    assert all(first < native(key) < last for key in (LOAD, CHECKS, ROLE))
    assert native(PAGE) > last


def test_skip_load_resumes_after_a_committed_load():
    first, last = block("if (-not $CheckOnly) {")
    skip_first, skip_last = block("if (-not $SkipLoad) {")
    assert first < skip_first < native(LOAD) < skip_last < last
    assert skip_last < native(CHECKS) < last and skip_last < native(ROLE) < last
    assert "-SkipLoad" in checks_after(ROLE)[-1]
    assert "[switch]$SkipLoad" in SCRIPT


def test_a_failed_check_on_loaded_data_says_use_another_database_not_skip_load():
    # exit 1 from the checks is a FAIL on the data itself; only exit 2 (no read) is fixed by a rerun
    # (verifier pass 2 on #193, S2)
    fail, other = checks_after(CHECKS)
    assert fail.startswith("if ($LASTEXITCODE -eq 1)")
    assert "another new, empty database" in fail and "do not point the host" in fail.lower()
    # a crash also exits 1, with a traceback and no FAIL lines: then -SkipLoad is right (delta on #193, SF2)
    assert "no FAIL lines" in fail and fail.index("another new, empty database") < fail.index("-SkipLoad")
    assert other.startswith("if ($LASTEXITCODE -ne 0)") and "-SkipLoad" in other


def test_a_call_that_never_started_says_so():
    for key in (LOAD, CHECKS, ROLE, PAGE):
        assert all("$LASTEXITCODE)" not in line or "did not start" in line for line in checks_after(key)), key
    assert "(exit $LASTEXITCODE)" not in SCRIPT


def test_python_is_resolved_from_the_callers_folder_and_taken_literally():
    first = next(i for i, line in enumerate(CODE) if line.startswith("$Python = $ExecutionContext"))
    assert "GetUnresolvedProviderPathFromPSPath($Python)" in CODE[first]
    assert first < next(i for i, line in enumerate(CODE) if line.startswith("Set-Location"))
    guard = next(line for line in CODE if "Python not found" in line)
    assert "Test-Path -LiteralPath $Python -PathType Leaf" in guard


def test_a_failed_load_does_not_claim_nothing_was_committed():
    message = checks_after(LOAD)[-1]
    assert "nothing was committed" not in message and "-SkipLoad" in message


def test_a_failed_page_check_names_the_old_database_and_the_next_step():
    message = checks_after(PAGE)[-1]
    assert "old database" in message and "-CheckOnly" in message and "See the FAIL lines" not in message


def test_the_page_check_takes_a_timeout():
    assert "[int]$Timeout" in SCRIPT and "--timeout $Timeout" in CODE[native(PAGE)]


def test_the_script_runs_its_own_checkouts_code():
    # a venv installed from another checkout would otherwise load that checkout's package and schema
    where = next((i for i, line in enumerate(CODE) if line.startswith("$env:PYTHONPATH")), None)
    assert where is not None and 'Join-Path $root "src"' in CODE[where]
    assert where < min(i for i, line in enumerate(CODE) if NATIVE.match(line))


SHELL = shutil.which("powershell") or shutil.which("pwsh")


@pytest.mark.skipif(SHELL is None, reason="no PowerShell on this machine")
def test_a_directory_named_python_exe_stops_before_any_step(tmp_path):
    # named *.exe, so only the leaf guard rejects it; given relative, so the message shows it resolved
    # from the caller's folder, not the checkout (delta on #193, SF3 and nit 2)
    (tmp_path / "python.exe").mkdir()
    out = subprocess.run([SHELL, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(SCRIPT_PATH),
                          "-Python", "python.exe", "-CheckOnly", "-Url", "https://127.0.0.1:9"],
                         capture_output=True, text=True, timeout=120, stdin=subprocess.DEVNULL, cwd=tmp_path)
    assert out.returncode == 2, out.stdout + out.stderr
    assert "Python not found" in out.stdout and "Step" not in out.stdout and "Done:" not in out.stdout
    assert str(tmp_path / "python.exe") in out.stdout.replace("\n", "")
