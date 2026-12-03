"""Section-level statute parser (DESIGN D2, section 3.4)."""
from .build import parse_fixture
from .model import Instrument, ParsedInstrument, ParseError, Provision

__all__ = ["Instrument", "ParseError", "ParsedInstrument", "Provision", "parse_fixture"]
