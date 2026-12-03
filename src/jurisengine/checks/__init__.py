"""Integrity checks (DESIGN section 4): pure functions over row snapshots."""
from .cells import check_cells
from .licences import check_licences
from .events import check_events
from .locales import check_locales
from .questions import check_questions

__all__ = ["check_cells", "check_events", "check_licences", "check_locales", "check_questions"]
