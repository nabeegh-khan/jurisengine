"""DESIGN 5.12 step 3, test 6 ("Secrets"). The repository holds Postgres URLs with a password only
in named fixture files, none a real credential, and no local settings dotfile. The build-output
scan the deploy workflow runs (scripts/deploy/scan_output.py) fails on such a URL in the project's
own files, and on any `.env` file, and leaves installed third-party packages (`_vendor/`) alone."""
import json
import subprocess
import sys

import pytest
from scan_output import PASSWORD_URL, findings, holds_password, main, read_text
from shipped import ROOT, tracked_files

# Built by searching the tracked files with PASSWORD_URL on 13 Nov 2026 (not from DESIGN's
# sentence): the CI service container's URL (localhost, CI-only password) and test URLs whose
# password is a marker. A new file holding such a URL fails the test until it is reviewed here.
FIXTURE_FILES = {
    ".github/workflows/ci.yml",
    "tests/service/test_connection_errors.py",
    "tests/test_checks_cli_modes.py",
    "tests/test_dbconnect.py",
    "tests/web/test_deployed.py",
    "tests/web/test_version.py",
    "tests/deploy/test_secret_urls.py",
    "tests/test_load_vectors.py",  # marker password, db.example.invalid (reviewed 17 Nov 2026)
}
MARKER = "PWSCAN6610"
URL = f"postgresql://jrag_app:{MARKER}@db.example.invalid:6543/postgres"


def test_password_urls_are_only_in_the_fixture_files():
    found = set()
    for name in tracked_files():
        path = ROOT / name
        if path.is_file() and holds_password(read_text(path)):
            found.add(name)
    assert found == FIXTURE_FILES


def test_no_tracked_file_is_a_local_settings_dotfile():
    assert [n for n in tracked_files() if n.rsplit("/", 1)[-1].startswith(".env")] == []


def test_the_pattern_wants_a_non_empty_password():
    assert PASSWORD_URL.search(URL)
    assert PASSWORD_URL.search("postgres://u:p@h/db")
    assert not PASSWORD_URL.search("postgresql://postgres:@localhost:5432/db")
    assert not PASSWORD_URL.search("postgresql://jrag@localhost:5432/db")
    assert not PASSWORD_URL.search("postgresql://localhost:5432/db")


HOLDS = {
    "url": URL,
    "conninfo": f"host=db.example.invalid port=6543 dbname=postgres user=jrag_app password={MARKER}",
    "conninfo-dbname-only": f"dbname=postgres password={MARKER}",
    "conninfo-quoted": f"host=db.example.invalid password='{MARKER} x'",
    "conninfo-spaces": f"host = db.example.invalid password = {MARKER}",
    "query-password": f"postgresql://jrag_app@db.example.invalid:6543/postgres?sslmode=require&password={MARKER}",
    "query-password-first": f"postgres://db.example.invalid/postgres?password={MARKER}",
    "json-escaped": f'{{"db": "postgresql:\\/\\/jrag_app:{MARKER}@db.example.invalid:6543\\/postgres"}}',
    "json-escaped-query": f'"postgresql:\\/\\/jrag_app@db.example.invalid\\/postgres?password={MARKER}"',
}
CLEAR = {
    "empty-url": "postgresql://postgres:@localhost:5432/db",
    "no-password-url": "postgresql://jrag@localhost:5432/db",
    "conninfo-empty": "host=localhost dbname=postgres user=postgres password=",
    "conninfo-empty-quoted": "host=localhost dbname=postgres password=''",
    "password-alone": f"password={MARKER}",
    "password-with-other-keys": f"user=jrag_app password={MARKER}",
    "query-empty": "postgresql://jrag@localhost/db?password=&sslmode=require",
    "query-other-key": "postgresql://jrag@localhost/db?sslmode=require&passwordless=1",
    "json-escaped-empty": '"postgresql:\\/\\/postgres:@localhost\\/db"',
    "other-scheme-query": f"https://example.invalid/?password={MARKER}",
}


@pytest.mark.parametrize("text", list(HOLDS.values()), ids=list(HOLDS))
def test_each_password_form_is_found(text):
    assert holds_password(text)
    assert holds_password(f"prefix\n  {text}  \nsuffix")


@pytest.mark.parametrize("text", list(CLEAR.values()), ids=list(CLEAR))
def test_an_empty_or_absent_password_is_not_a_finding(text):
    assert not holds_password(text)


def test_a_file_that_is_not_utf8_is_read_byte_for_byte(tmp_path):
    """A password made only of bytes that are not UTF-8 would vanish under a lossy decode."""
    path = tmp_path / "settings.bin"
    path.write_bytes(b"\xff\xfe junk\npostgresql://jrag_app:\xe9\xe9\xe9@db.example.invalid/postgres\n")
    assert holds_password(read_text(path))


def _output(tmp_path, file_map: dict[str, str], project: dict[str, str]):
    """A build output with one function whose file map points into a project folder."""
    root, output = tmp_path / "project", tmp_path / "project" / ".vercel" / "output"
    func = output / "functions" / "app.func"
    func.mkdir(parents=True)
    (func / ".vc-config.json").write_text(json.dumps({"handler": "h.vc_handler", "filePathMap": file_map}),
                                          encoding="utf-8")
    (output / "config.json").write_text("{}", encoding="utf-8")
    for rel, text in project.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text, encoding="utf-8")
    return output, root


CLEAN = {"app.py": "app.py", "src/a.py": "src/a.py",
         "_vendor/lib.py": ".vercel/python/site-packages/lib.py"}


def test_a_clean_output_passes(tmp_path):
    output, root = _output(tmp_path, CLEAN, {"app.py": "x = 1\n", "src/a.py": "y = 2\n"})
    assert findings(output, root) == []


def test_a_project_file_with_a_password_url_fails_and_the_url_is_not_reported(tmp_path):
    output, root = _output(tmp_path, CLEAN, {"app.py": "x = 1\n", "src/a.py": f"URL = '{URL}'\n"})
    found = findings(output, root)
    assert len(found) == 1 and "src/a.py" in found[0]
    assert MARKER not in found[0]


def test_a_password_url_written_into_the_output_fails(tmp_path):
    output, root = _output(tmp_path, CLEAN, {"app.py": "x = 1\n", "src/a.py": "y = 2\n"})
    (output / "functions" / "app.func" / "settings.json").write_text(json.dumps({"db": URL}), encoding="utf-8")
    assert len(findings(output, root)) == 1


def test_an_env_file_in_the_file_map_fails(tmp_path):
    output, root = _output(tmp_path, {**CLEAN, ".env.local": ".env.local"},
                           {"app.py": "x = 1\n", "src/a.py": "y = 2\n", ".env.local": "A=1\n"})
    found = findings(output, root)
    assert len(found) == 1 and ".env.local" in found[0]


def test_an_env_file_present_in_the_output_fails(tmp_path):
    output, root = _output(tmp_path, CLEAN, {"app.py": "x = 1\n", "src/a.py": "y = 2\n"})
    (output / "functions" / "app.func" / ".env.production.local").write_text("A=1\n", encoding="utf-8")
    assert len(findings(output, root)) == 1


def test_vendored_packages_are_not_read(tmp_path):
    output, root = _output(tmp_path, CLEAN, {"app.py": "x = 1\n", "src/a.py": "y = 2\n",
                                             ".vercel/python/site-packages/lib.py": f"U = '{URL}'\n"})
    vendor = output / "functions" / "app.func" / "_vendor"
    vendor.mkdir()
    (vendor / "copied.py").write_text(f"U = '{URL}'\n", encoding="utf-8")
    assert findings(output, root) == []


@pytest.mark.parametrize("name", ["conninfo", "query-password", "json-escaped"])
def test_each_new_form_in_a_project_file_fails_the_scan(tmp_path, name):
    output, root = _output(tmp_path, CLEAN, {"app.py": "x = 1\n", "src/a.py": f"S = {HOLDS[name]!r}\n"})
    found = findings(output, root)
    assert len(found) == 1 and "src/a.py" in found[0] and MARKER not in found[0]


def test_a_non_utf8_project_file_is_scanned_not_skipped(tmp_path):
    output, root = _output(tmp_path, CLEAN, {"app.py": "x = 1\n", "src/a.py": "y = 2\n"})
    (root / "src" / "a.py").write_bytes(b"# \xff\nU = 'postgresql://jrag_app:\xe9\xe9@db.example.invalid/x'\n")
    assert len(findings(output, root)) == 1


def test_an_empty_password_passes(tmp_path):
    output, root = _output(tmp_path, CLEAN, {"app.py": "U = 'postgresql://postgres:@localhost/x'\n",
                                             "src/a.py": "y = 2\n"})
    assert findings(output, root) == []


def test_the_command_fails_and_prints_no_url(tmp_path, capsys):
    output, root = _output(tmp_path, CLEAN, {"app.py": "x = 1\n", "src/a.py": f"URL = '{URL}'\n"})
    assert main([str(output), "--project-root", str(root)]) == 1
    printed = capsys.readouterr()
    assert MARKER not in printed.out + printed.err and "src/a.py" in printed.out + printed.err


def test_the_command_passes_a_clean_output(tmp_path):
    output, root = _output(tmp_path, CLEAN, {"app.py": "x = 1\n", "src/a.py": "y = 2\n"})
    assert main([str(output), "--project-root", str(root)]) == 0


def test_the_script_runs_with_the_standard_library_alone(tmp_path):
    """-S: no site-packages, so the script cannot lean on an installed package."""
    output, root = _output(tmp_path, CLEAN, {"app.py": "x = 1\n", "src/a.py": "y = 2\n"})
    script = ROOT / "scripts" / "deploy" / "scan_output.py"
    out = subprocess.run([sys.executable, "-I", "-S", str(script), str(output), "--project-root", str(root)],
                         capture_output=True, text=True, timeout=60)
    assert out.returncode == 0, out.stdout + out.stderr
