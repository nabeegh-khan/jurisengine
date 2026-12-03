"""Numbers an answer states, and whether its cited sections contain them (DESIGN D3, 6.1).

One rule for the validator (which refuses the answer) and the harness (which measures
it), so the gate and the metric cannot drift (review #38 B6)."""
import re
from collections.abc import Iterable

NUMBER = re.compile(r"\d+(?:\.\d+)?")
ISO_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")


def claimed_numbers(text: str, labels: Iterable[str]) -> list[str]:
    """Numbers in the text that are claims: citation labels, section IDs and ISO dates
    are removed first, longest label first so a short label never leaves part of a
    longer one behind (`s. 2` inside `s. 22(1)`)."""
    for label in sorted({l for l in labels if l}, key=len, reverse=True):
        text = text.replace(label, " ")
    return NUMBER.findall(ISO_DATE.sub(" ", text))


def ungrounded_numbers(text: str, labels: Iterable[str], cited_texts: Iterable[str]) -> list[str]:
    """Claimed numbers found in none of the cited texts, each once, in order of appearance."""
    available = set(NUMBER.findall(" ".join(cited_texts)))
    missing: list[str] = []
    for number in claimed_numbers(text, labels):
        if number not in available and number not in missing:
            missing.append(number)
    return missing


QUOTE_WINDOW = 8  # words in a run that counts as quoting a section (DESIGN D3)


def quotes_section(text: str, section_text: str) -> bool:
    """True when the answer carries a verbatim run of the section: its whole text, or
    QUOTE_WINDOW consecutive words of it, compared after collapsing whitespace."""
    answer = " ".join(text.split())
    words = section_text.split()
    if not words:
        return False
    if len(words) <= QUOTE_WINDOW:
        return " ".join(words) in answer
    return any(" ".join(words[i:i + QUOTE_WINDOW]) in answer
               for i in range(len(words) - QUOTE_WINDOW + 1))


def nonverbatim_quotes(text: str, cited: Iterable[tuple[str, str, str]]) -> list[str]:
    """Section IDs whose template quote line (`<citation>: "<span>"`, DESIGN D3, S5a) carries a
    span that is not a substring of the section's stored text, whitespace collapsed.
    `cited` is (section_id, citation label, stored text). Other lines are not quotes."""
    stored: dict[tuple[str, str], str] = {}
    for section_id, label, section_text in cited:
        stored.setdefault((section_id, label), section_text)
    bad: list[str] = []
    for section_id, label, span in template_quotes(text, list(stored)):
        if span not in " ".join(stored[(section_id, label)].split()) and section_id not in bad:
            bad.append(section_id)
    return bad


def template_quotes(text: str, labels: Iterable[tuple[str, str]]) -> list[tuple[str, str, str]]:
    """(section_id, label, span) for each template quote line (`<label>: "<span>"`, D3), the
    span whitespace-collapsed; `labels` is (section_id, citation label). A line is matched
    against the first label whose prefix it carries; other lines are not quotes."""
    labels = list(labels)
    quotes: list[tuple[str, str, str]] = []
    for line in text.splitlines():
        for section_id, label in labels:
            prefix = f'{label}: "'
            if line.startswith(prefix) and line.endswith('"') and len(line) > len(prefix):
                quotes.append((section_id, label, " ".join(line[len(prefix):-1].split())))
                break
    return quotes
