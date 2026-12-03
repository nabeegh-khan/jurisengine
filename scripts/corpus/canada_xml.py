"""Justice Laws XML to provision lines, for one Part of an Act.

Elements: Heading (Label, TitleText), Section (MarginalNote, Label, Text,
Subsection, Paragraph, Definition), Subsection (MarginalNote, Label, Text,
Paragraph), Paragraph (Label, Text, Subparagraph). HistoricalNote and
RelatedOrNotInForce content are dropped.
"""
import xml.etree.ElementTree as ET

from .fixture import Line, clean

_DROP = {"HistoricalNote", "RelatedOrNotInForce", "MarginalNote", "Label"}


def parse(xml: bytes, part: str) -> list[Line]:
    body = ET.fromstring(xml).find("Body")
    if body is None:
        raise ValueError("no <Body> element")
    lines: list[Line] = []
    inside = False
    for element in body:
        if element.tag == "Heading":
            title = _heading_text(element)
            if element.get("level") == "1" and title.upper().startswith("PART"):
                inside = title.upper().split(" ", 2)[:2] == part.upper().split(" ", 2)[:2]
            if inside:
                lines.append(Line("heading", "", title))
        elif element.tag == "Section" and inside:
            lines.extend(_section(element))
    if not any(line.kind == "section" for line in lines):
        raise ValueError(f"{part} not found, or it has no sections")
    return lines


def _heading_text(heading: ET.Element) -> str:
    return clean(" ".join(_text(heading.find(t)) for t in ("Label", "TitleText")))


def _section(section: ET.Element) -> list[Line]:
    lines = _note(section)
    number = _text(section.find("Label"))
    own = section.find("Text")
    subsections = section.findall("Subsection")
    if own is not None or not subsections:
        lines.append(Line("section", number, _text(own)))
        lines.extend(_children(section))
    for i, sub in enumerate(subsections):
        label = _text(sub.find("Label")).strip("()")
        if i == 0 and own is None:
            lines.extend(_note(sub))
            lines.append(Line("section", number, f"({label}) {_text(sub.find('Text'))}"))
        else:
            lines.extend(_note(sub))
            lines.append(Line("subsection", label, _text(sub.find("Text"))))
        lines.extend(_children(sub))
    return lines


def _children(parent: ET.Element) -> list[Line]:
    """Clauses and continuation text under a section or subsection."""
    lines: list[Line] = []
    for child in parent:
        if child.tag == "Paragraph":
            lines.append(Line("clause", _text(child.find("Label")).strip("()"), _text(child.find("Text"))))
            lines.extend(_deeper(child))
        elif child.tag in ("Definition", "ContinuedSectionSubsection", "ContinuedParagraph"):
            lines.append(Line("text", "", _flat(child)))
    return lines


def _deeper(parent: ET.Element) -> list[Line]:
    """Everything below a clause becomes indented continuation text."""
    lines: list[Line] = []
    for child in parent:
        if child.tag in _DROP or child.tag == "Text":
            continue
        label = _text(child.find("Label"))
        lines.append(Line("text", "", clean(f"{label} {_text(child.find('Text'))}")))
        lines.extend(_deeper(child))
    return lines


def _note(element: ET.Element) -> list[Line]:
    note = element.find("MarginalNote")
    return [Line("heading", "", _text(note))] if note is not None else []


def _text(element: ET.Element | None) -> str:
    return clean(_joined(element)) if element is not None else ""


# Structural children start a new word; inline ones (defined terms, cross
# references) sit inside running text, so no space is added before them.
_SPACED = {"Label", "Text", "Paragraph", "Subparagraph", "Clause", "Subclause", "Repealed",
           "ContinuedParagraph", "ContinuedSectionSubsection"}


def _joined(element: ET.Element) -> str:
    parts = [element.text or ""]
    for child in element:
        parts.append((" " if child.tag in _SPACED else "") + _joined(child) + (child.tail or ""))
    return "".join(parts)


def _flat(element: ET.Element) -> str:
    return clean(" ".join(_text(c) for c in element if c.tag not in _DROP))
