"""Alberta King's Printer HTML (a Word export) to provision lines.

Markup (unquoted class names): <p class=Sidenote|Sidenote2|Heading|DivisionTitle|PartTitle>
headings; <p class=Section> with the number in a SectionNumber* span and an opening
subsection label in <b>; <p class=Subsection> with a bold "(n)" label, or with no
label as closing words after a list; <p class=Clause> whose text starts "(a)";
Subclause, Paragraph, Subparagraph and andoror are continuation text. The five
MsoNormal paragraphs of s. 121 have no structural class and are read by their
leading marker. Citation paragraphs (amendment history) and the table of contents
are dropped. See docs/CORPUS.md section 6.
"""
import re
from html.parser import HTMLParser

from .fixture import Line, clean

_HEADINGS = {"Sidenote", "Sidenote2", "Heading", "DivisionTitle", "PartTitle"}
_CONTINUATION = {"Subclause", "Paragraph", "Subparagraph", "andoror"}
_DROP = {"Citation", "Title", "Chapter", "Preamble", "Enacting"}
_QUOTES = ("“", '"')  # a lettered item that opens with a quotation mark is a definition
_LABEL = re.compile(r"^\(\d+(?:\.\d+)*\)$")
_SUBSECTION_RANGE = re.compile(r"^(?:,|and|to|-)\s*\(\d+(?:\.\d+)*\)\s+Repealed\b")
_CLAUSE = re.compile(r"^\(([a-z]+(?:\.\d+)?)\)\s*(.*)$")
_SECTION_TEXT = re.compile(r"^(\d+(?:\.\d+)*)\s*(\(\d+(?:\.\d+)*\)\s*)?(.*)$")
_HISTORY = re.compile(r"^(?:RSA \d{4}|SA \d{4}|\d{4} c)")
# A repealed range: "9 and 10 Repealed ...", or, when each number has its own span (as in the
# source), "9 10 and Repealed ..." once the spans are joined.
_REPEALED_RANGE = re.compile(
    r"^\d+(?:\.\d+)*\s+(?:(?:and|to)\s+)?\d+(?:\.\d+)*\s+(?:(?:and|to)\s+)?Repealed\b")


class _Paragraphs(HTMLParser):
    """Collect each <p> as (class, section number, bold label, body)."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.paragraphs: list[tuple[str, str, str, str]] = []
        self._p: dict | None = None
        self._number_depth = 0
        self._span_depth = 0
        self._bold = False

    def handle_starttag(self, tag, attrs):
        cls = dict(attrs).get("class") or ""
        if tag == "p":
            self._p = {"cls": cls, "number": "", "bold": "", "body": ""}
            self._span_depth = self._number_depth = 0
        elif self._p is None:
            return
        elif tag == "span":
            self._span_depth += 1
            if cls.startswith("SectionNumber") and not self._number_depth:
                self._number_depth = self._span_depth
        elif tag == "b":
            self._bold = True
        elif tag == "br":
            self._p["body"] += " "

    def handle_endtag(self, tag):
        if self._p is None:
            return
        if tag == "span":
            if self._number_depth == self._span_depth:
                self._number_depth = 0
            self._span_depth -= 1
        elif tag == "b":
            self._bold = False
        elif tag == "p":
            p = self._p
            self.paragraphs.append((p["cls"], p["number"], p["bold"], p["body"]))
            self._p = None

    def handle_data(self, data):
        if self._p is None:
            return
        if self._number_depth:
            self._p["number"] += data
        elif self._bold and not self._p["body"].strip():
            self._p["bold"] += data
        else:
            self._p["body"] += data


def _norm(text: str) -> str:
    return clean(text.replace("‑", "-"))


def parse(html: str) -> list[Line]:
    reader = _Paragraphs()
    reader.feed(html)
    lines: list[Line] = []
    for cls, number, bold, body in reader.paragraphs:
        line = _classify(cls, _norm(number), _norm(bold), _norm(body))
        if line is None:
            continue
        opened = any(x.kind == "section" for x in lines)
        if line.kind == "heading" or opened or line.kind == "section":
            lines.append(line)  # text before the first section (the preamble) is not provision text
    return lines


def _classify(cls: str, number: str, bold: str, body: str) -> Line | None:
    if cls.startswith("TOC") or cls in _DROP:
        return None
    if cls in _HEADINGS:
        return Line("heading", "", body)
    if cls == "MsoNormal":
        return _by_marker(number, bold, body)
    if cls == "Section":
        return _section(number, bold, body)
    if cls == "Subsection":
        if number:  # a section stub styled as a subsection ("140 Repealed ...")
            return _section(number, bold, body)
        if body.startswith("(NOTE:"):  # a King's Printer editorial note, not statute text
            return None
        if bold and not _LABEL.match(bold):  # "Division 10 Repealed ...": a repeal record
            return None
        if bold and _SUBSECTION_RANGE.match(body):  # "(3), (4) Repealed ...": a repealed range
            return None
        if bold:
            return Line("subsection", bold.strip("()"), body)
        return _section_stub(body) or (Line("text", "", body) if body else None)
    if cls == "Clause":
        m = _CLAUSE.match(body)
        if m is None or m.group(2).startswith(_QUOTES):  # a definition stays text, label kept
            return Line("text", "", body)
        return Line("clause", m.group(1), m.group(2))
    if cls in _CONTINUATION:
        return Line("text", "", body) if body else None
    return Line("text", "", body) if body else None


def _section(number: str, bold: str, body: str) -> Line | None:
    text = clean(f"{bold} {body}")
    if not number:  # a Section-styled paragraph with no number (the preamble's recitals)
        return Line("text", "", text) if text else None
    if _REPEALED_RANGE.match(f"{number} {text}"):
        return None
    return Line("section", number, text)


def _section_stub(body: str) -> Line | None:
    """A Subsection paragraph that is really a section stub ("139 Repealed ...")."""
    m = _SECTION_TEXT.match(body)
    if m and not m.group(2) and m.group(3).startswith("Repealed"):
        return Line("section", m.group(1), m.group(3))
    return None


def _by_marker(number: str, bold: str, body: str) -> Line | None:
    if number:
        return _section(number, bold, body)
    if bold:
        return Line("subsection", bold.strip("()"), body)
    if _HISTORY.match(body) or not body:
        return None
    m = _CLAUSE.match(body)
    if m:
        return Line("clause", m.group(1), m.group(2))
    return Line("text", "", body)
