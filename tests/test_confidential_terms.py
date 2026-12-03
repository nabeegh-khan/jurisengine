"""No tracked file names a confidential term (the partner this was built for is never named).

The terms are not stored in the repository. They come from the environment variable
JRAG_CONFIDENTIAL_TERMS (comma-separated) or from the git-ignored file
tests/confidential_terms.local.txt (one term per line, `#` starts a comment). With neither present
the repository scan skips with a message; the matcher tests still run on a stand-in term.
Each term is kept in memory only as its length and the SHA-256 of its lower-case form. In every
tracked file, every window of that length inside a run of ASCII letters is hashed and compared, so
the term is found alone, in CamelCase and inside a compound word.
"""

import hashlib
import os
import re
import subprocess
from collections.abc import Mapping
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
LOCAL_LIST = REPO / "tests" / "confidential_terms.local.txt"
ENV_VAR = "JRAG_CONFIDENTIAL_TERMS"
LETTERS = re.compile(r"[A-Za-z]+")


def _digest(term: str) -> tuple[int, str]:
    low = term.strip().lower().encode("ascii")
    return len(low), hashlib.sha256(low).hexdigest()


def load_terms(env: Mapping[str, str] | None = None, local_list: Path = LOCAL_LIST) -> frozenset[tuple[int, str]]:
    """(length, sha256) of each configured term; empty when nothing is configured."""
    env = os.environ if env is None else env
    raw = [t for t in env.get(ENV_VAR, "").split(",")]
    if local_list.is_file():
        for line in local_list.read_text(encoding="utf-8").splitlines():
            raw.append(line.split("#", 1)[0])
    return frozenset(_digest(t) for t in raw if t.strip().isascii() and t.strip().isalpha())


FORBIDDEN = load_terms()


def tracked_files() -> list[Path]:
    out = subprocess.run(
        ["git", "ls-files", "-z"], cwd=REPO, check=True, capture_output=True
    ).stdout
    return [REPO / name for name in out.decode("utf-8").split("\0") if name]


def forbidden_words(text: str, terms: frozenset[tuple[int, str]] = FORBIDDEN) -> set[str]:
    """The letter runs that contain a hashed term anywhere inside them, in any case."""
    hits = set()
    for run in set(LETTERS.findall(text)):
        low = run.lower().encode("ascii")
        if any(hashlib.sha256(low[i:i + n]).hexdigest() == h
               for n, h in terms for i in range(len(low) - n + 1)):
            hits.add(run)
    return hits


def test_forbidden_words_finds_a_hashed_term_in_any_case():
    # A stand-in hash proves the matcher; the real list stays hashed.
    probe = frozenset({(7, hashlib.sha256(b"zzprobe").hexdigest())})
    assert forbidden_words("the Zzprobe's rule and ZZPROBE", probe) == {"Zzprobe", "ZZPROBE"}
    assert forbidden_words("an ordinary sentence about overtime") == set()


def test_a_term_glued_to_other_letters_is_found():
    # Verifier pass 1 on #132: CamelCase and compounds hid the term from whole-word matching.
    probe = frozenset({(7, hashlib.sha256(b"zzprobe").hexdigest())})
    for text in ("ZzprobeCorp", "zzprobeco", "theZZPROBEteam"):
        assert forbidden_words(text, probe), text


def test_no_tracked_file_names_a_confidential_term():
    if not FORBIDDEN:
        pytest.skip(f"no confidential terms configured: set {ENV_VAR} or create {LOCAL_LIST.name}")
    files = tracked_files()
    assert len(files) > 100, "git ls-files returned too few files; is this a checkout?"
    hits = []
    for path in files:
        try:
            # Not UTF-8 (binary, Latin-1): replaced characters keep the ASCII runs scannable.
            text = path.read_bytes().decode("utf-8", errors="replace")
        except (FileNotFoundError, IsADirectoryError, PermissionError):
            continue  # deleted in the working tree, or a submodule path on Windows
        if forbidden_words(text):
            hits.append(str(path.relative_to(REPO)))
    assert hits == [], f"confidential term found in: {hits}"


def test_terms_load_from_the_environment_and_the_local_file(tmp_path):
    local = tmp_path / "terms.txt"
    local.write_text("# a comment\nZzfile  # trailing\n\n", encoding="utf-8")
    assert load_terms({}, tmp_path / "missing.txt") == frozenset()
    got = load_terms({ENV_VAR: "Zzenv, Zzother"}, local)
    assert got == {_digest("zzenv"), _digest("zzother"), _digest("zzfile")}
    assert forbidden_words("a ZzenvCorp memo", got) == {"ZzenvCorp"}
