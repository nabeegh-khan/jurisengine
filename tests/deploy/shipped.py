"""The files the host would put in the function bundle (DESIGN 5.12 step 3, test 2): the tracked
files plus the files the workflow generates before the build, less those matched by the
`excludeFiles` glob of vercel.json. The glob is read the way the host's glob reads it: one brace
list of patterns, `**` for any number of folders, `*` and `?` within one path segment."""
import json
import os
import re
import subprocess
import sys
from functools import cache
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ENTRY = "app.py"  # the function's key under `functions` in vercel.json

# Fresh interpreter: import the host's entrypoint, build the Postgres parts the first request
# builds (fake connection: their constructors run no query), then list every path constant of a
# loaded jurisengine module that lies in the checkout (the module-level paths built from the
# module's own location, such as `parents[3] / "data" / ...`). Those are the files the app opens.
RUNTIME_PATHS = r"""
import json, pathlib, sys
root = pathlib.Path(sys.argv[1]).resolve()
sys.path.insert(0, str(root))
import app
from jurisengine.web import deployed
deployed.postgres_parts(object())
found = set()
for name, module in list(sys.modules.items()):
    if name.split(".")[0] != "jurisengine":
        continue
    for value in vars(module).values():
        if isinstance(value, pathlib.PurePath):
            path = pathlib.Path(value).resolve()
            if path.is_relative_to(root) and path != root:
                found.add(path.relative_to(root).as_posix())
print(json.dumps(sorted(found)))
"""


def generated_files() -> list[str]:
    """Written by the workflow before the build, so absent from git (DESIGN 5.12 step 3 (c))."""
    from jurisengine.web.version import COMMIT_FILE
    return [COMMIT_FILE.resolve().relative_to(ROOT).as_posix()]


def tracked_files() -> list[str]:
    out = subprocess.run(["git", "ls-files", "-z"], cwd=ROOT, capture_output=True, check=True).stdout
    return [name for name in out.decode("utf-8").split("\0") if name]


def vercel_config() -> dict:
    return json.loads((ROOT / "vercel.json").read_text(encoding="utf-8"))


def exclude_glob() -> str:
    return vercel_config()["functions"][ENTRY]["excludeFiles"]


def expand_braces(glob: str) -> list[str]:
    """One brace list, no nesting: `{a,b/**}` is the patterns `a` and `b/**`."""
    if glob.startswith("{") and glob.endswith("}"):
        return [part for part in glob[1:-1].split(",") if part]
    return [glob]


def _segment(segment: str) -> str:
    return "".join("[^/]*" if c == "*" else "[^/]" if c == "?" else re.escape(c) for c in segment)


def glob_regex(pattern: str) -> re.Pattern:
    """`**` as a whole segment matches any number of folders (or, last, anything below)."""
    parts = pattern.split("/")
    regex = ""
    for i, part in enumerate(parts):
        last = i == len(parts) - 1
        if part == "**":
            regex += ".*" if last else "(?:[^/]+/)*"
        else:
            regex += _segment(part) + ("" if last else "/")
    return re.compile(regex + r"\Z")


def excluded(path: str, glob: str) -> bool:
    return any(glob_regex(p).match(path) for p in expand_braces(glob))


def shipped(files: list[str], glob: str) -> list[str]:
    return sorted(f for f in set(files) if not excluded(f, glob))


def shipped_files() -> list[str]:
    return shipped(tracked_files() + generated_files(), exclude_glob())


@cache
def runtime_paths() -> tuple[str, ...]:
    """The files and folders the deployed app opens, found from the code (RUNTIME_PATHS), so a
    data file another change adds to the request path is found without editing a list."""
    env = {k: v for k, v in os.environ.items() if k != "JRAG_DATABASE_URL"}
    out = subprocess.run([sys.executable, "-I", "-c", RUNTIME_PATHS, str(ROOT)], cwd=ROOT, env=env,
                         capture_output=True, text=True, timeout=120)
    if out.returncode != 0:
        raise RuntimeError(out.stderr)
    return tuple(json.loads(out.stdout))


def needed(path: str, runtime: tuple[str, ...], package: str, root_files: tuple[str, ...]) -> bool:
    """A shipped file belongs in the bundle: the package's code, a root file the host needs, a
    run-time file, or a file inside a run-time folder."""
    return (path.startswith(package) or path in root_files or path in runtime
            or any(path.startswith(r + "/") for r in runtime))
