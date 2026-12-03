"""New Brunswick laws.gnb.ca HTML (consolidated Acts) to provision lines.

The statute sits in <div id="mainContent-document">; every structural element is a <div>
whose id names its place: `se:16_1` (section 16.1), `se:24-ss:1_1` (subsection 24(1.1)),
`...-p1:a` (a lettered paragraph, a clause here), `...-p2:i` and `...-c1:a` (lower levels,
continuation text), `...-df:<key>` (a definition), `...-pv-nb:1` (closing words after a list),
`se:<n>-sh` (the marginal note), `ga:...` (Part and group headings). Section and subsection
numbers are printed in <a class="linkOtherLang"> and taken from the id instead; a paragraph's
printed label "(a)" is read from its <span class="label">. History notes
(div.historicalnote), the repeal records printed beside a group heading's title, Schedule A (`sc-nb:`)
and the closing proclamation notes (`na-nb:`) are not provision text and are dropped. Words are
kept as printed (licence condition 1). See docs/CORPUS.md section 6.
"""
import re
from dataclasses import dataclass, field
from html.parser import HTMLParser

from .fixture import Line, clean

_PROVISION = re.compile(r"^se:(\d+(?:_\d+)*)(?:-ss:(\d+(?:_\d+)*))?(.*)$")
_LEVEL = re.compile(r"-(p\d|c\d|df|pv)(?:-nb)?:([^-]+)")
_LABEL = re.compile(r"^\(([^()\s]+)\)$")


@dataclass
class _Unit:
    id: str
    heading: bool  # a marginal note (se:<n>-sh) or a Part or group heading (ga:...)
    label: str = ""
    parts: list[str] = field(default_factory=list)

    @property
    def text(self) -> str:
        return clean("".join(self.parts))


class _Units(HTMLParser):
    """Collect each id'd unit's own text, in document order, skipping dropped markup."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.units: list[_Unit] = []
        self._stack: list[tuple[str, str]] = []  # (tag, role) for every open element
        self._open: list[_Unit] = []  # id'd units open, innermost last
        self._inside = False

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if a.get("id") == "mainContent-document":
            self._inside = True
        if not self._inside:
            return
        if tag == "br" and self._open:
            self._target().parts.append(" ")  # an unclosed <br>
        if tag in ("br", "img", "input", "meta", "link"):
            return
        if tag == "div" and self._open:
            self._target().parts.append(" ")  # a block boundary separates words ("I" / "DEFINITIONS")
        role = self._role(tag, a)
        if role == "unit":
            unit = _Unit(a["id"], heading=a["id"].startswith("ga:") or a["id"].endswith("-sh"))
            self.units.append(unit)
            self._open.append(unit)
        self._stack.append((tag, role))

    def handle_startendtag(self, tag, attrs):
        if tag == "br" and self._inside and self._open:  # "RELATED<br/>UNFAIR EMPLOYER ACTION"
            self._target().parts.append(" ")
        # <a class="partitions"/> and the like carry no text and open nothing

    def handle_endtag(self, tag):
        if not self._inside or tag in ("br", "img", "input", "meta", "link"):
            return
        if all(open_tag != tag for open_tag, _ in self._stack):
            return  # a stray end tag closes nothing (verifier pass 1 on #204)
        while self._stack:
            open_tag, role = self._stack.pop()
            if role == "unit":
                self._open.pop()
            if open_tag == tag:
                break
        if not self._stack:
            self._inside = False  # the end of mainContent-document

    def handle_data(self, data):
        if not self._inside or not self._open:
            return
        roles = {role for _, role in self._stack}
        if roles & {"drop", "number"}:
            return
        unit = self._target()
        if unit.id.startswith("ga:") and "title" not in roles:
            return  # a heading's words are its number and title; a repeal record beside them is not
        if "label" in roles and _is_paragraph(unit.id):
            unit.label += data
        else:
            unit.parts.append(data)

    def _target(self) -> _Unit:
        """A heading's title div is its own id but belongs to the outermost open ga: heading."""
        for unit in self._open:
            if unit.id.startswith("ga:"):
                return unit
        return self._open[-1]

    def _role(self, tag: str, a: dict) -> str:
        cls, ident = (a.get("class") or "").split(), a.get("id") or ""
        if ident.startswith(("sc-nb:", "na-nb:")) or "historicalnote" in cls:
            return "drop"
        in_heading = any(u.id.startswith("ga:") for u in self._open)
        if in_heading and "head-5" in cls:
            return "title"  # the Part number ("I") and the title ("DEFINITIONS")
        if tag == "div" and (ident.startswith("se:") or (ident.startswith("ga:") and not in_heading)):
            return "unit"
        if tag == "a" and "linkOtherLang" in cls:
            return "number"
        if tag == "span" and cls == ["label"]:
            return "label"
        return ""


def _is_paragraph(ident: str) -> bool:
    return bool(re.search(r"-(p\d|c\d):[^-]+$", ident))


def _number(raw: str) -> str:
    return raw.replace("_", ".")


def parse(html: str) -> list[Line]:
    reader = _Units()
    reader.feed(html)
    return list(_lines(_headings_first(reader.units)))


def _headings_first(units: list[_Unit]) -> list[_Unit]:
    """A section's marginal note opens inside the section's div; put it before the section."""
    out: list[_Unit] = []
    for unit in units:
        if unit.id.endswith("-sh") and out and out[-1].id == unit.id[:-3]:
            out.insert(len(out) - 1, unit)
        else:
            out.append(unit)
    return out


def _lines(units: list[_Unit]):
    pending: str | None = None  # a section number whose words start in its first subsection
    for unit in units:
        if unit.heading:
            if unit.text:
                yield Line("heading", "", unit.text)
            continue
        m = _PROVISION.match(unit.id)
        if m is None:
            raise ValueError(f"unexpected unit id {unit.id!r}")
        section, subsection, rest = _number(m.group(1)), m.group(2), m.group(3)
        if not subsection and not rest:  # the section itself
            if unit.text:
                yield Line("section", section, unit.text)
            else:
                pending = section
            continue
        if subsection and not rest:
            number = _number(subsection)
            if pending == section:
                yield Line("section", section, f"({number}) {unit.text}")
                pending = None
            else:
                yield Line("subsection", number, unit.text)
            continue
        if pending == section:
            raise ValueError(f"section {section} has no words before {unit.id!r}")
        yield _lower(unit, rest)


def _lower(unit: _Unit, rest: str) -> Line:
    levels = _LEVEL.findall(rest)
    if not levels:
        raise ValueError(f"unexpected unit id {unit.id!r}")
    kind, key = levels[-1]
    if kind == "p1" and len(levels) == 1:  # a lettered paragraph straight under a provision
        label = _LABEL.match(re.sub(r"\s+", "", unit.label))
        if label is None or label.group(1) != _number(key):
            raise ValueError(f"label {unit.label!r} does not match {unit.id!r}")
        return Line("clause", label.group(1), unit.text)
    printed = re.sub(r"\s+", "", unit.label)
    return Line("text", "", clean(f"{printed} {unit.text}"))
