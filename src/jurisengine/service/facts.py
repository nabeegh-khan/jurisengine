"""The effective-dated facts jurisdiction resolution reads (DESIGN D6, section 3.1)."""
from dataclasses import dataclass
from datetime import date


@dataclass(frozen=True)
class Employment:
    """One employment_event row joined to its location's jurisdiction."""
    location_jurisdiction: str
    federal_work: bool | None  # None: the record does not say (review #38 B5)
    hired_in: str | None
    effective_from: date
    effective_to: date | None


@dataclass(frozen=True)
class Residence:
    jurisdiction: str
    kind: str  # residence | domicile
    effective_from: date
    effective_to: date | None


@dataclass(frozen=True)
class Presence:
    """An employer_presence row: residence, domicile, undertaking, head_office or office."""
    jurisdiction: str
    kind: str
    effective_from: date
    effective_to: date | None


@dataclass(frozen=True)
class Facts:
    employments: tuple[Employment, ...]
    residences: tuple[Residence, ...]
    presences: tuple[Presence, ...]


def in_force(row, as_of: date) -> bool:
    """Intervals are [effective_from, effective_to); a null end is open."""
    return row.effective_from <= as_of and (row.effective_to is None or as_of < row.effective_to)


def ended_before(row, as_of: date) -> bool:
    return row.effective_to is not None and row.effective_to <= as_of
