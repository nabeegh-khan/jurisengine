"""Ontario e-Laws Word (.doc) download to provision lines.

The Word file's text stream is 8-bit (cp1252). Paragraphs end in CR; hyperlink
fields are \\x13 code \\x14 visible-text \\x15. Paragraph shapes in e-Laws files:
Part heading "PART VIII\\x0bOVERTIME PAY"; section "22 (1)\\xa0\\xa0text" or
"143 text"; subsection "(1.1)\\xa0\\xa0text"; clause-level items "\\t(a)\\ttext".
"""
import re

from .fixture import Line

_FIELD = re.compile(r"\x13[^\x13\x14\x15]*\x14([^\x13\x14\x15]*)\x15")
_BARE_FIELD = re.compile(r"\x13[^\x13\x14\x15]*\x15")
_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")

_PART = re.compile(r"(PART [IVXLCDM]+(?:\.\d+)?)\x0b(.*)", re.I)
_PART_REPEALED = re.compile(r"Part [IVXLCDM]+(?:\.\d+)?:", re.I)
# A section opener is followed by two no-break spaces, or by one space and an
# uppercase letter or opening quote; a formula such as "2 × A" is not an opener.
_SECTION = re.compile(r"(\d{1,3}(?:\.\d+)*)(?:\s*\((\d+(?:\.\d+)*)\))?(?:\xa0\xa0| (?=[A-Z\u201c\x22]))(.*)")
_SUBSECTION = re.compile(r"\((\d+(?:\.\d+)*)\)[\xa0 ]+(.*)")  # (2.0.1) has two decimal levels
_CLAUSE = re.compile(r"\t\(([a-z]+(?:\.\d+)?)\)\t(.*)")
_RANGE = re.compile(r"\s*\(?\d[\d.]*\)?-\(?\d[\d.]*\)?(\s|$)")
_AMENDMENT = re.compile(r"\b(1[89]|20)\d\d, c\.|\d{1,2}/\d{1,2}/\d{4}|no effect")
# "(3), (4) Repealed: ..." lists repealed subsections with no text, like "(3)-(5)".
_REPEALED_LIST = re.compile(r"\(\d[\d.]*\)(?:\s*(?:,|and)\s*\(\d[\d.]*\))+\s+Repealed")
_AMENDMENTS_START = "Section Amendments with date in force"
_END = "______"
_NOTE = "Note: On a day to be named by proclamation"


def paragraphs(raw: bytes) -> list[str]:
    # The .doc stream mixes text with binary structures, so bytes cp1252 leaves
    # undefined are expected and dropped; text-level checks catch real loss.
    text = raw.decode("cp1252", errors="ignore")
    previous = None
    while previous != text:  # fields can nest
        previous, text = text, _FIELD.sub(r"\1", text)
    text = _BARE_FIELD.sub("", text).replace("\x01", "")
    return text.split("\r")


def classify(paras: list[str]) -> list[Line]:
    body = _drop_not_in_force(_body(paras))
    lines: list[Line] = []
    last: tuple[int, ...] = ()
    headings = _heading_flags(body)
    for i, para in enumerate(body):
        line = _classify_one(para, headings[i])
        if line.kind == "section":
            key = tuple(int(n) for n in line.number.split("."))
            if key <= last:  # section numbers only increase; this is body text
                line = Line("text", "", f"{line.number} {line.text}")
            else:
                last = key
        lines.append(line)
    return lines


def _body(paras: list[str]) -> list[str]:
    """Paragraphs from the first body Part heading to the end rule, without
    the table of contents, amendment-history blocks, ranges or blanks."""
    kept, started, in_amendments = [], False, False
    for para in paras:
        if not started:
            started = bool(_PART.fullmatch(para)) and "\x07" not in para
            if not started:
                continue
        if para.startswith(_END):
            break
        if para.startswith(_AMENDMENTS_START):
            in_amendments = True
            continue
        if in_amendments and _is_amendment_line(para):
            continue
        in_amendments = False
        if para.strip() and "\x07" not in para and not _RANGE.match(para) and not _REPEALED_LIST.match(para):
            kept.append(para)
    return kept


def _is_amendment_line(para: str) -> bool:
    """An amendment-history line; never a note, Part heading or provision
    opener, which also carry Act citations ("143 Repealed: 2019, c. 12")."""
    if para.startswith(_NOTE) or _PART.fullmatch(para) or _PART_REPEALED.match(para) or _opener(para):
        return False
    return bool(_AMENDMENT.search(para) or _RANGE.match(para) or not para.strip())


def _drop_not_in_force(paras: list[str]) -> list[str]:
    """Drop "Note: On a day to be named by proclamation" paragraphs. When the
    note introduces new text ("the following substituted/section"), also drop
    that text: one subsection for a substitution, one section for an added
    section. The unit ends at the next opener of that rank (or above); a
    marginal note leading into that opener is kept."""
    kept: list[str] = []
    skip, skipped_opener, ends_at_section = False, False, False
    for i, para in enumerate(paras):
        if para.startswith(_NOTE):
            if "following" in para:
                skip, skipped_opener = True, False
                ends_at_section = "following section" in para
            continue
        if skip:
            nxt = paras[i + 1] if i + 1 < len(paras) else ""
            ending = _ends_unit(para, ends_at_section) or (
                not _opener(para) and _ends_unit(nxt, ends_at_section))
            if not (skipped_opener and ending):
                skipped_opener = skipped_opener or _opener(para)
                continue
            skip = False
        kept.append(para)
    return kept


def _opener(para: str) -> bool:
    return bool(_SECTION.fullmatch(para) or _SUBSECTION.fullmatch(para))


def _ends_unit(para: str, ends_at_section: bool) -> bool:
    if _SECTION.fullmatch(para) or _PART.fullmatch(para):
        return True
    return not ends_at_section and bool(_SUBSECTION.fullmatch(para))


def _classify_one(para: str, is_heading: bool) -> Line:
    if m := _PART.fullmatch(para):
        return Line("heading", "", f"{m.group(1).upper()} {_plain(m.group(2)).upper()}")
    if _PART_REPEALED.match(para):
        return Line("heading", "", _plain(para))
    if m := _SECTION.fullmatch(para):
        sub = f"({m.group(2)}) " if m.group(2) else ""
        return Line("section", m.group(1), sub + _plain(m.group(3)))
    if m := _SUBSECTION.fullmatch(para):
        return Line("subsection", m.group(1), _plain(m.group(2)))
    if m := _CLAUSE.fullmatch(para):
        return Line("clause", m.group(1), _plain(m.group(2)))
    if para.startswith("\t"):
        return Line("text", "", _plain(para))
    return Line("heading" if is_heading else "text", "", _plain(para))


def _heading_flags(body: list[str]) -> list[bool]:
    """A markerless, heading-shaped paragraph is a heading when it leads into a
    provision opener, a Part heading or another heading (stacked marginal notes
    and sub-Part titles). Definitions and list lines stay continuation text."""
    flags = [False] * len(body)
    for i in range(len(body) - 2, -1, -1):
        nxt = body[i + 1]
        leads_in = _opener(nxt) or bool(_PART.fullmatch(nxt)) or flags[i + 1]
        flags[i] = leads_in and _markerless(body[i]) and _heading_shaped(body[i])
    return flags


def _markerless(para: str) -> bool:
    return not (para.startswith("\t") or _PART.fullmatch(para) or _PART_REPEALED.match(para)
                or _opener(para))


def _heading_shaped(para: str) -> bool:
    """Short, not a definition (those open with a quotation mark), and not a
    clause-like line (those end in ';', ',' or ':'). A marginal note may end
    in '.' or a closing quote ("Deductions, etc.", "Meaning of “establishment”")."""
    text = _plain(para)
    return (0 < len(text) <= 100 and text[0] not in _OPENING_QUOTES
            and text[-1] not in _LIST_PUNCTUATION and not _AMENDMENT.search(text))


_OPENING_QUOTES = "“‘\"'"
_LIST_PUNCTUATION = ";,:"


def _plain(text: str) -> str:
    return " ".join(_CONTROL.sub(" ", text).split())
