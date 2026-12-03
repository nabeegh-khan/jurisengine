"""`python -m jurisengine.shifts <dataset dir> <request.json>` on the demo request (DESIGN 5.21)."""
import json
import subprocess
import sys

from shift_helpers import DATA, ROOT

REQUEST = DATA / "requests" / "priya_october.json"


def _run(*args):
    return subprocess.run([sys.executable, "-m", "jurisengine.shifts", str(DATA), str(REQUEST), *args],
                          capture_output=True, text=True, encoding="utf-8", cwd=ROOT, check=False)


def test_cli_prints_json():
    done = _run("--json")
    assert done.returncode == 0, done.stderr
    result = json.loads(done.stdout)
    assert result["status"] == "PARTIAL"
    assert result["total_overtime_hours"]["total"] == 9.5


def test_cli_prints_text():
    done = _run()
    assert done.returncode == 0, done.stderr
    first = done.stdout.splitlines()[0]
    assert first == "Overtime from shift records: emp-1a2b3c09, 2026-10-01 to 2026-10-31: PARTIAL"
    assert "Total overtime required: 9.5 hours" in done.stdout


def test_cli_unreadable_request_exits_2(tmp_path):
    missing = tmp_path / "nope.json"
    done = subprocess.run([sys.executable, "-m", "jurisengine.shifts", str(DATA), str(missing)],
                          capture_output=True, text=True, cwd=ROOT, check=False)
    assert done.returncode == 2
    assert done.stderr.startswith("error: ")
