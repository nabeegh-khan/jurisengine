"""#186 (DESIGN 5.30): a count of one takes the singular on the card. The three-province card read
"Overtime: 1 hours over 44". The page joins every computed count to its unit through hoursOf(n);
the helper is run under Node, and no `${...} hours` template is left outside it."""
import json
import re
import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PAGE = (ROOT / "src" / "jurisengine" / "web" / "page.html").read_text(encoding="utf-8")


def _function(name: str) -> str:
    match = re.search(rf"function {name}\(.*?\n}}\n", PAGE, re.S)
    assert match, f"page.html has no function {name}"
    return match.group(0)


def test_hours_of_is_singular_for_exactly_one():
    node = shutil.which("node")
    assert node, "Node is needed to run the page's helper (GitHub's Ubuntu runners ship it)"
    script = _function("hoursOf") + "console.log(JSON.stringify([0, 1, 1.5, 2, 46].map(hoursOf)));"
    out = subprocess.run([node, "-e", script], capture_output=True, text=True, timeout=30, stdin=subprocess.DEVNULL)
    assert out.returncode == 0, out.stderr
    assert json.loads(out.stdout) == ["0 hours", "1 hour", "1.5 hours", "2 hours", "46 hours"]


def test_no_count_is_joined_to_hours_outside_the_helper():
    body = PAGE.replace(_function("hoursOf"), "")
    assert re.findall(r"\$\{[^}]+\} hours", body) == []


def test_the_split_week_overtime_line_uses_the_helper():
    fn = _function("splitWeek")
    assert "hoursOf(b.overtime)" in fn
    assert "1 hours" not in PAGE
