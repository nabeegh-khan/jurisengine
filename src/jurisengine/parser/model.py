"""Value types the parser produces."""
from dataclasses import dataclass, field
from datetime import date


class ParseError(ValueError):
    """The fixture breaks the format in DESIGN section 3.4."""


@dataclass(frozen=True)
class Instrument:
    id: str
    jurisdiction: str
    title: str
    short_cite: str
    kind: str
    consolidation_date: date
    in_force_from: date
    source_url: str
    licence: str
    read_date: date
    read_method: str
    scope_rule: str
    scope_citation: str
    scope_url: str


@dataclass
class Provision:
    id: str
    parent_id: str | None
    level: str  # section | subsection | clause
    number: str
    citation: str
    in_force_from: date
    heading: str | None = None  # part heading in force where the provision sits (R2)
    text: str = ""


@dataclass
class ParsedInstrument:
    instrument: Instrument
    provisions: list[Provision] = field(default_factory=list)
