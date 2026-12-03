"""DESIGN D8, 6.13: the jurisdictions whose publisher's terms forbid storing the statute text, read from
docs/CORPUS.md: a section 1 heading ending "not ingested", or a licence register row whose "Storable?"
cell says no."""
import re
from pathlib import Path

_NOT_INGESTED = re.compile(r"^### .*\(`(CA(?:-[A-Z]{2})?)`\), not ingested\s*$", re.M)
_REGISTER_ROW = re.compile(r"^\| [^|]*\(`(CA(?:-[A-Z]{2})?)`\) \|.*\| ([^|]*) \|\s*$", re.M)
_REGISTER_HEADING = "### Licence register"
_NEXT_HEADING = re.compile(r"^#{1,3} ", re.M)
_NO = re.compile(r"^(no\b|not shown storable|not storable)", re.I)
_YES = re.compile(r"^yes\b", re.I)


def _register(corpus_md: str) -> str:
    """The text from the register heading to the next heading of any level."""
    start = corpus_md.index(_REGISTER_HEADING)
    body = corpus_md.index("\n", start) + 1
    following = _NEXT_HEADING.search(corpus_md, body)
    return corpus_md[start:following.start()] if following else corpus_md[start:]


def not_ingested_headings(corpus_md: str) -> set[str]:
    return set(_NOT_INGESTED.findall(corpus_md))


def register_not_storable(corpus_md: str) -> set[str]:
    """Register rows (`| Name (`CA-XX`) | terms | Storable? |`) whose last cell begins with a no (bold
    and case ignored). A cell that begins with neither a yes nor a no is an error, so a new row is
    never dropped from the set by its wording."""
    found = set()
    for code, storable in _REGISTER_ROW.findall(_register(corpus_md)):
        cell = storable.replace("*", "").strip()
        if _NO.match(cell):
            found.add(code)
        elif not _YES.match(cell):
            raise ValueError(f"licence register row {code}: 'Storable?' is neither yes nor no: {cell[:60]!r}")
    return found


def licence_restricted(root: Path) -> set[str]:
    text = (Path(root) / "docs" / "CORPUS.md").read_text(encoding="utf-8")
    return not_ingested_headings(text) | register_not_storable(text)
