"""Line-by-line state machine from fixture text to provisions."""
from .header import build_instrument, read_header_line
from .markers import Marker, inserted_in_order, is_roman, match_marker, opens_clause, roman_value
from .model import ParsedInstrument, ParseError, Provision


class _Builder:
    def __init__(self) -> None:
        self.fields: dict[str, str] = {}
        self.doc: ParsedInstrument | None = None
        self.section: Provision | None = None
        self.subsection: Provision | None = None
        self.clause: Provision | None = None
        self.seen: set[str] = set()
        self.heading: str | None = None
        self.next_marker: str | None = None
        self.last_subclause: str | None = None

    @property
    def open(self) -> Provision | None:
        return self.clause or self.subsection or self.section

    def feed(self, line: str, lineno: int, next_marker: str | None = None) -> None:
        stripped = line.strip()
        if not stripped:
            return
        if line[0].isspace() and self.doc is not None:
            self._continue(stripped, lineno)
            return
        if stripped.startswith("#"):
            self.heading = stripped.lstrip("#").strip() or None
            return
        if stripped.startswith("@"):
            if self.doc is not None:
                raise ParseError(f"line {lineno}: header field after first provision")
            read_header_line(stripped, lineno, self.fields)
            return
        if self.doc is None:
            self.doc = ParsedInstrument(build_instrument(self.fields))
        if line[0].isspace():
            self._continue(stripped, lineno)
            return
        marker = match_marker(stripped)
        if marker is None:
            raise ParseError(f"line {lineno}: no provision marker and not indented")
        self.next_marker = next_marker
        self._open(marker, lineno)

    def finish(self) -> ParsedInstrument:
        if self.doc is None:
            self.doc = ParsedInstrument(build_instrument(self.fields))
        _require_text_or_children(self.doc.provisions)
        return self.doc

    def _continue(self, text: str, lineno: int) -> None:
        if self.open is None:
            raise ParseError(f"line {lineno}: continuation before any section")
        _append(self.open, text)

    def _open(self, marker: Marker, lineno: int) -> None:
        if marker.kind == "section":
            self._open_section(marker, lineno)
        elif marker.kind == "subsection":
            self._open_subsection(marker, lineno)
        else:
            self._open_letter(marker, lineno)

    def _open_section(self, marker: Marker, lineno: int) -> None:
        self.section = self._new(None, "section", marker.number, f"s{marker.number}", lineno)
        self.subsection = self.clause = None
        self.last_subclause = None
        inner = match_marker(marker.rest) if marker.rest.startswith("(") else None
        if inner is not None and inner.kind == "subsection":
            self._open(inner, lineno)
        else:
            _append(self.section, marker.rest)

    def _open_subsection(self, marker: Marker, lineno: int) -> None:
        if self.section is None:
            raise ParseError(f"line {lineno}: subsection ({marker.number}) before any section")
        if self.subsection is None and self.clause is not None:
            raise ParseError(f"line {lineno}: section {self.section.number} already has clauses; "
                             f"it cannot also have subsection ({marker.number}) (DESIGN 3.1)")
        path = f"{_path(self.section)}({marker.number})"
        self.subsection = self._new(self.section, "subsection", marker.number, path, lineno)
        self.clause = None
        self.last_subclause = None
        _append(self.subsection, marker.rest)

    def _open_letter(self, marker: Marker, lineno: int) -> None:
        parent = self.subsection or self.section
        if parent is None:
            raise ParseError(f"line {lineno}: clause ({marker.number}) before any section")
        open_token = self.clause.number if self.clause else None
        if self._continues_subclauses(marker) or self._first_subclause_of_h(marker):
            self._add_subclause(marker)
        elif opens_clause(marker.number, open_token):
            path = f"{_path(parent)}({marker.number})"
            self.clause = self._new(parent, "clause", marker.number, path, lineno)
            self.last_subclause = None
            _append(self.clause, marker.rest)
        elif (self.clause is not None and is_roman(marker.number)
              and inserted_in_order(marker.number, self.last_subclause)):
            self._add_subclause(marker)
        else:
            raise ParseError(f"line {lineno}: unexpected marker ({marker.number})")

    def _continues_subclauses(self, marker: Marker) -> bool:
        """The next roman numeral after the open clause's last subclause (DESIGN 3.4, rule 1)."""
        return (self.last_subclause is not None and is_roman(marker.number)
                and roman_value(marker.number) == roman_value(self.last_subclause) + 1)

    def _add_subclause(self, marker: Marker) -> None:
        assert self.clause is not None
        _append(self.clause, f"({marker.number}) {marker.rest}")
        self.last_subclause = marker.number

    def _first_subclause_of_h(self, marker: Marker) -> bool:
        """`(i)` after clause `(h)` is a subclause when `(ii)` comes next (DESIGN 3.4)."""
        return (marker.number == "i" and self.clause is not None
                and self.clause.number == "h" and self.last_subclause is None
                and (self.next_marker or "").startswith("(ii)"))

    def _new(self, parent: Provision | None, level: str, number: str,
             path: str, lineno: int) -> Provision:
        assert self.doc is not None
        inst = self.doc.instrument
        pid = f"{inst.id}:{path}"
        if pid in self.seen:
            raise ParseError(f"line {lineno}: duplicate provision {pid}")
        self.seen.add(pid)
        prov = Provision(
            id=pid, parent_id=parent.id if parent else None, level=level,
            number=number, citation=f"{inst.short_cite}, s. {path[1:]}",
            in_force_from=inst.in_force_from, heading=self.heading)
        self.doc.provisions.append(prov)
        return prov


def _require_text_or_children(provisions: list[Provision]) -> None:
    """A provision may be blank only when its wording sits in its children (DESIGN 3.4)."""
    parents = {p.parent_id for p in provisions}
    for p in provisions:
        if not p.text.strip() and p.id not in parents:
            raise ParseError(f"{p.id} has no text and no provisions under it")


def _path(prov: Provision) -> str:
    return prov.id.partition(":")[2]


def _append(prov: Provision, text: str) -> None:
    text = text.strip()
    if text:
        prov.text = f"{prov.text} {text}" if prov.text else text


def parse_fixture(text: str) -> ParsedInstrument:
    """Parse one instrument in the DESIGN 3.4 fixture format."""
    builder = _Builder()
    lines = text.removeprefix("\ufeff").splitlines()  # tolerate a byte order mark
    following = _next_marker_lines(lines)
    for lineno, line in enumerate(lines, start=1):
        builder.feed(line, lineno, following[lineno - 1])
    return builder.finish()


def _next_marker_lines(lines: list[str]) -> list[str | None]:
    """For each line, the next unindented, non-header, non-heading line after it."""
    result: list[str | None] = [None] * len(lines)
    upcoming: str | None = None
    for i in range(len(lines) - 1, -1, -1):
        result[i] = upcoming
        line = lines[i]
        if line and not line[0].isspace() and line[0] not in "#@":
            upcoming = line.strip()
    return result
