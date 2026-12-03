"""Render converted provisions in the parser's fixture format (DESIGN 3.4)."""
import re
from dataclasses import astuple, dataclass, fields

KINDS = ("heading", "section", "subsection", "clause", "text")
_SPACE = re.compile(r"\s+")
_NUMBER = {
    "section": re.compile(r"\d+(?:\.\d+)*"),
    "subsection": re.compile(r"\d+(?:\.\d+)*"),
    "clause": re.compile(r"[a-z]+(?:\.\d+)?"),
}


@dataclass(frozen=True)
class Header:
    instrument: str
    jurisdiction: str
    title: str
    short_cite: str
    kind: str
    consolidation_date: str
    in_force_from: str
    source_url: str
    licence: str
    read_date: str
    read_method: str
    scope_rule: str
    scope_citation: str
    scope_url: str


@dataclass(frozen=True)
class Line:
    kind: str  # one of KINDS; "text" continues the open provision
    number: str
    text: str


def clean(text: str) -> str:
    """Collapse all whitespace, including no-break spaces and tabs, to single spaces."""
    return _SPACE.sub(" ", text).strip()


def render(header: Header, lines: list[Line]) -> str:
    out = [_header_line(f.name, v) for f, v in zip(fields(header), astuple(header))]
    ordered = demote_subclauses(demote_definition_clauses(lines))
    out += [r for r in (_render_line(line) for line in ordered) if r is not None]
    return "\n".join(out) + "\n"


def demote_subclauses(lines: list[Line]) -> list[Line]:
    """A lettered item opens a clause only if it follows the open clause, the
    same rule the parser applies (DESIGN 3.4): `a` first, then the next letter,
    or the same or next letter with a decimal suffix (`a.1`). Anything else
    (`(i)`, `(v.1)` inside a clause) is a subclause, so it becomes text.
    Checked in the parser's order (DESIGN 3.4): (1) the next roman numeral
    after the open clause's last subclause is a subclause, even if it is also
    the next letter; (2) `(i)` straight after clause `(h)` is a subclause when
    the next lettered item is `(ii)`; (3) the letter rules; (4) any other
    marker inside an open clause is a subclause."""
    out: list[Line] = []
    open_clause: str | None = None
    last_roman: str | None = None
    for index, line in enumerate(lines):
        if line.kind in ("section", "subsection"):
            open_clause, last_roman = None, None
        elif line.kind == "clause":
            number = line.number
            if last_roman is not None and number == _next_roman(last_roman):
                last_roman, line = number, _as_text(line)
            elif last_roman is None and _starts_subclauses(lines, index, open_clause):
                last_roman, line = number, _as_text(line)
            elif _follows(number, open_clause):
                open_clause, last_roman = number, None
            elif open_clause is not None and number.partition(".")[0] in _ROMANS:
                last_roman, line = number, _as_text(line)  # (v.1) is an inserted subclause
            elif not _NUMBER["clause"].fullmatch(number):
                line = _as_text(line)  # not a letter label at all; render keeps it as text
            else:
                # Neither the next letter nor a roman subclause: a gap such as
                # (b) then (d) means a clause was lost, so fail as the parser does.
                raise ValueError(f"lettered item ({number}) does not follow clause ({open_clause})")
        out.append(line)
    return out


_ROMANS = ["i", "ii", "iii", "iv", "v", "vi", "vii", "viii", "ix", "x", "xi", "xii",
           "xiii", "xiv", "xv", "xvi", "xvii", "xviii", "xix", "xx"]


def _next_roman(numeral: str) -> str | None:
    position = _ROMANS.index(numeral) if numeral in _ROMANS else -1
    return _ROMANS[position + 1] if 0 <= position < len(_ROMANS) - 1 else None


def _starts_subclauses(lines: list[Line], index: int, open_clause: str | None) -> bool:
    """True for an `(i)` straight after clause `(h)` whose next lettered item
    in the same provision is `(ii)`."""
    if lines[index].number != "i" or open_clause != "h":
        return False
    for later in lines[index + 1:]:
        if later.kind in ("section", "subsection"):
            return False
        if later.kind == "clause":
            return later.number == "ii"
    return False


def _as_text(line: Line) -> Line:
    label = f"({line.number}) " if line.number else ""
    return Line("text", "", label + line.text)


def _follows(number: str, open_clause: str | None) -> bool:
    letter, _, suffix = number.partition(".")
    if len(letter) != 1:
        return False
    if open_clause is None:
        return letter == "a" and not suffix
    current = open_clause.partition(".")[0]
    if suffix:
        return letter in (current, chr(ord(current) + 1))
    return letter == chr(ord(current) + 1)


def demote_definition_clauses(lines: list[Line]) -> list[Line]:
    """Inside a provision whose first content after the opener is continuation
    text (a list of definitions), lettered items belong to a definition, not to
    the provision, so they become continuation text."""
    out: list[Line] = []
    demote = seen_clause = False
    for line in lines:
        if line.kind in ("section", "subsection"):
            demote = seen_clause = False
        elif line.kind == "text" and not seen_clause:
            demote = True
        elif line.kind == "clause":
            if demote:
                line = _as_text(line)
            else:
                seen_clause = True
        out.append(line)
    return out


def _header_line(key: str, value: str) -> str:
    if "\n" in value or "\r" in value:
        raise ValueError(f"header field @{key} must be one line")
    return f"@{key} {value}"


def _render_line(line: Line) -> str | None:
    if line.kind not in KINDS:
        raise ValueError(f"unknown line kind {line.kind!r}")
    text = clean(line.text)
    if line.kind == "heading":
        return f"# {text}" if text else None
    if line.kind == "text" or not _NUMBER[line.kind].fullmatch(line.number):
        return _continuation(line, text)
    if line.kind == "section":
        return f"{line.number} {text}".rstrip()
    return f"({line.number}) {text}".rstrip()


def _continuation(line: Line, text: str) -> str | None:
    """Text lines, and markers whose label is not a valid provision number
    (for example "(4) and (5)" or an unlabelled bullet), continue the open provision."""
    label = ""
    if line.kind == "section" and line.number:
        label = f"{line.number} "
    elif line.kind in ("subsection", "clause") and line.number:
        label = f"({line.number}) "
    out = clean(label + text)
    return f"    {out}" if out else None
