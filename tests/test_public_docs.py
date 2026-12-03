"""#188: the public README and the documents it links to are written in project voice. They name no
internal task file, private log or working file, presentation ("pitch"; this also blocks "pitched"),
person behind a decision, internal session or agent name, or the hosted project reference."""
import re
from pathlib import Path

import pytest
from test_confidential_terms import forbidden_words

ROOT = Path(__file__).resolve().parents[1]
LINKED = ["README.md", "docs/ARCHITECTURE.md", "docs/CORPUS.md", "docs/DECISIONS.md", "docs/DESIGN.md",
          "docs/EVAL.md", "docs/OVERVIEW.md", "docs/REPRODUCE.md", "docs/RESULTS.md", "docs/USER_GUIDE.md",
          "docs/literature/DESIGN_MAP.md"]
INTERNAL = {
    "internal task file": re.compile(r"BUILD\.md"),
    "private log": re.compile(r"private (verifier )?log", re.I),
    "internal working file": re.compile(r"BLOCKED|AGENT_LOG"),  # case-sensitive: "Blocked:" is page text
    "presentation": re.compile(r"\bpitch", re.I),
    "person behind a decision": re.compile(r"Nabeegh|\bhis rule\b"),  # case-sensitive: the repo URL holds the lower-case handle
    "internal session name": re.compile(r"builder-\d|\bthe chat\b|other tabs|\btab \d", re.I),
}
# The hosted project reference, as its length and the SHA-256 of its lower-case form, matched in every
# window of that length inside each run of letters (verifier pass 1 on #192: a regex on its context
# missed it alone and flagged ordinary 20-letter words).
HOSTED_REFERENCE = frozenset({(20, "52e630d44c0371ea42e72068c21b9f6301c12e1ecdbe345061a007c87167c7a3")})


@pytest.mark.parametrize("path", LINKED)
def test_a_linked_document_has_no_internal_wording(path):
    text = (ROOT / path).read_text(encoding="utf-8")
    found = [f"{path}:{n}: {kind}" for n, line in enumerate(text.splitlines(), 1)
             for kind, pattern in INTERNAL.items() if pattern.search(line)]
    found += [f"{path}: hosted project reference ({w})" for w in forbidden_words(text, HOSTED_REFERENCE)]
    assert found == []


def test_the_linked_list_covers_every_document_the_readme_links():
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert "README.md" in LINKED
    linked = {m for m in re.findall(r"\]\(([^)#\s]+\.md)", readme) if not m.startswith("http")}
    assert linked <= set(LINKED), sorted(linked - set(LINKED))


def test_the_hosted_reference_is_found_alone_and_ordinary_words_are_not():
    probe = frozenset({(20, __import__("hashlib").sha256(b"zzzzzzzzzzzzzzzzzzzz").hexdigest())})
    assert forbidden_words("(ref `zzzzzzzzzzzzzzzzzzzz`, region)", probe)
    assert not forbidden_words("internationalization is out of project scope", HOSTED_REFERENCE)
