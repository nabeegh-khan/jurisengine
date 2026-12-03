"""BC Laws complete-Act HTML to provision lines.

Markup: <h4> marginal note; <p class="sec"> with the section number in
<span class="secnumholder"><b>40</b> (1) </span>; <p class="sub">, <p class="para">
and <p class="subpara"> with the label in <span class="holder">; classes
containing "sandwich" and "def" are text that continues the open provision.
"""
from html.parser import HTMLParser

from .fixture import Line, clean

_LABEL_SPANS = {"secnumholder", "holder"}
_SKIP = {"copyright", "currencysingle", "sizemedium", "sizesmall"}


class _Blocks(HTMLParser):
    """Collect each <p>/<h4> as (tag, classes, bold, label, body)."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.blocks: list[tuple[str, set[str], str, str, str]] = []
        self._block: dict | None = None
        self._label_depth = 0
        self._span_depth = 0
        self._in_bold = False
        self._table_start: int | None = None
        self._rows: list[dict | None] = []  # parallel to blocks: the row dict for table rows
        self._table_rule = False

    def handle_starttag(self, tag, attrs):
        classes = set((dict(attrs).get("class") or "").split())
        if tag == "table":
            self._table_start, self._table_rule = len(self.blocks), False
        elif tag == "tr":  # a table row (formula, definition list or table) is one text block
            self._block = {"tag": "tr", "classes": set(), "bold": "", "label": "", "body": "", "cells": []}
        elif tag == "td" and self._block is not None and self._block["tag"] == "tr":
            self._block["body"] += " "
            self._block["cells"].append("")
        elif tag == "hr" and self._block is not None and self._block["tag"] == "tr":
            self._block["rule"] = self._table_rule = True
        elif tag in ("p", "h4") and not (self._block and self._block["tag"] == "tr"):
            self._block = {"tag": tag, "classes": classes, "bold": "", "label": "", "body": ""}
        elif tag == "span" and self._block is not None:
            self._span_depth += 1
            if classes & _LABEL_SPANS and not self._label_depth:
                self._label_depth = self._span_depth
        elif tag == "b":
            self._in_bold = True

    def handle_endtag(self, tag):
        if tag == "span" and self._block is not None:
            if self._label_depth == self._span_depth:
                self._label_depth = 0
            self._span_depth -= 1
        elif tag == "b":
            self._in_bold = False
        elif tag == "table" and self._table_start is not None:
            if self._table_rule:
                self._merge_fraction(self._table_start)
            self._table_start = None
        elif self._block is not None and (tag == "tr" or (tag in ("p", "h4") and self._block["tag"] != "tr")):
            b = self._block
            self.blocks.append((b["tag"], b["classes"], b["bold"], b["label"], b["body"]))
            self._rows.append(b if b["tag"] == "tr" else None)
            self._block, self._span_depth, self._label_depth = None, 0, 0

    def handle_data(self, data):
        if self._block is None:
            return
        if self._label_depth and self._in_bold:
            self._block["bold"] += data
        elif self._label_depth:
            self._block["label"] += data
        else:
            self._block["body"] += data
            if self._block.get("cells"):
                self._block["cells"][-1] += data

    def _merge_fraction(self, start: int) -> None:
        """A table with a rule row is a stacked fraction: lead and numerator in
        the first row, denominator after the rule. Write it as 'lead (num/den)'."""
        rows = [r for r in self._rows[start:] if r is not None]
        k = next(i for i, r in enumerate(rows) if r.get("rule"))
        cells = rows[0]["cells"]
        lead, numerator = " ".join(cells[:-1]), cells[-1]
        denominator = " ".join(c for r in rows[k + 1:] for c in r["cells"])
        merged = f"{lead} ({clean(numerator)}/{clean(denominator)})"
        self.blocks[start:] = [("tr", set(), "", "", merged)]
        self._rows[start:] = [None]


def parse(html: str) -> list[Line]:
    reader = _Blocks()
    reader.feed(html)
    lines: list[Line] = []
    for tag, classes, bold, label, body in reader.blocks:
        line = _classify(tag, classes, clean(bold), clean(label), clean(body))
        if line is not None and (lines or line.kind == "heading"):
            lines.append(line)
    return lines


def _classify(tag, classes, bold, label, body) -> Line | None:
    if tag == "h4" or classes == {"part"}:
        return Line("heading", "", body)
    if classes & _SKIP:
        return None
    if any("sandwich" in c for c in classes) or "def" in classes:
        return Line("text", "", clean(f"{label} {body}"))
    if "sec" in classes:
        return Line("section", bold, clean(f"{label} {body}"))
    if "sub" in classes:
        return Line("subsection", label.strip("()"), body)
    if "para" in classes:
        return Line("clause", label.strip("()"), body)
    return Line("text", "", clean(f"{label} {body}"))
