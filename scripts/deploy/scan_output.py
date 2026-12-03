"""Fail the deploy if the host's build output holds a Postgres URL with a password, or a local
settings dotfile (`.env*`), among the project's own files (DESIGN 5.12 "Secrets", step 3).

The project's own files are those a function's `.vc-config.json` maps from the project (its
`filePathMap`, outside `_vendor/`) and the files written into the output folder itself (outside
any `_vendor/` folder). Installed third-party packages are not read. A finding names the file,
never the URL. Standard library only: the workflow runs it before anything is installed.

    python scripts/deploy/scan_output.py .vercel/output [--project-root .]
"""
import argparse
import json
import re
import sys
from collections.abc import Iterator
from pathlib import Path

# The repository test (tests/deploy/test_secret_urls.py) uses the same check (holds_password).
# An empty password is never a finding (`postgres:@`, `password=`, `password=''`, `?password=&`).
# A Postgres scheme, its two slashes plain or escaped (`\/` in JSON, `\\/` in a string literal).
SCHEME = r"postgres(?:ql)?(?:\+[a-z0-9]+)?:(?:\\*/){2}"
# A Postgres URL whose password part is not empty.
PASSWORD_URL = re.compile(SCHEME + r"[^\s:@/]*:[^\s@/]+@", re.IGNORECASE)
# A non-empty `password=` query parameter on a Postgres URL.
QUERY_PASSWORD = re.compile(SCHEME + r"[^\s'\"?]*\?(?:[^\s'\"#]*&)?password=[^&\s'\"#]+", re.IGNORECASE)
# Key=value connection settings (libpq conninfo): a non-empty password, plain or single-quoted...
CONNINFO_PASSWORD = re.compile(r"(?<![\w.])password\s*=\s*(?:'(?:[^'\\]|\\.)+'|[^\s'\"]+)", re.IGNORECASE)
# ...on a line that also names where to connect.
CONNINFO_TARGET = re.compile(r"(?<![\w.])(?:host|hostaddr|dbname)\s*=", re.IGNORECASE)
VENDOR = "_vendor"


def holds_password(text: str) -> bool:
    """True if the text holds a Postgres password in any of the forms above."""
    if PASSWORD_URL.search(text) or QUERY_PASSWORD.search(text):
        return True
    return any(CONNINFO_PASSWORD.search(line) and CONNINFO_TARGET.search(line) for line in text.splitlines())


def read_text(path: Path) -> str:
    """The file as UTF-8, or byte for byte (Latin-1) if it is not UTF-8: never skipped or lossy."""
    data = path.read_bytes()
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        return data.decode("latin-1")


def is_settings_dotfile(name: str) -> bool:
    return Path(name).name.startswith(".env")


def _mapped(config: Path, project_root: Path) -> Iterator[tuple[str, Path]]:
    file_map = json.loads(config.read_text(encoding="utf-8")).get("filePathMap", {})
    for key, source in file_map.items():
        if key.split("/")[0] != VENDOR:
            yield key, project_root / source


def project_files(output: Path, project_root: Path) -> Iterator[tuple[str, Path]]:
    """(label, path) of every project file in the output, mapped or written there."""
    for path in sorted(p for p in output.rglob("*") if p.is_file()):
        relative = path.relative_to(output)
        if VENDOR in relative.parts:
            continue
        yield relative.as_posix(), path
        if path.name == ".vc-config.json":
            yield from _mapped(path, project_root)


def findings(output: Path, project_root: Path) -> list[str]:
    found = []
    for label, path in project_files(output, project_root):
        if is_settings_dotfile(label) or is_settings_dotfile(path.name):
            found.append(f"local settings dotfile in the build output: {label}")
        elif path.is_file() and holds_password(read_text(path)):
            found.append(f"Postgres URL with a password in: {label}")
    return found


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("output", type=Path, help="the build output folder (.vercel/output)")
    parser.add_argument("--project-root", type=Path, default=Path.cwd(),
                        help="the folder the file maps are relative to (default: the current folder)")
    args = parser.parse_args(argv)
    if not args.output.is_dir():
        print(f"no build output at {args.output}", file=sys.stderr)
        return 2
    found = findings(args.output, args.project_root)
    for line in found:
        print(line)
    if found:
        print(f"{len(found)} finding(s): the build output must not hold these (DESIGN 5.12 Secrets)")
        return 1
    print("build output scan: no Postgres URL with a password and no settings dotfile in the project's files")
    return 0


if __name__ == "__main__":
    sys.exit(main())
