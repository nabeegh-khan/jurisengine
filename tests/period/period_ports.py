"""Paths and a ports wrapper shared by the DESIGN 5.20 tests (imported by name, unlike conftest)."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CORPUS = ROOT / "data" / "corpus"
SEED = ROOT / "data" / "seed"


class TextOverride:
    """Ports whose provision_text returns `replace(text)` for one section ID (test 13)."""

    def __init__(self, inner, section_id, replace):
        self._inner, self._id, self._replace = inner, section_id, replace

    def provision_text(self, section_id, as_of):
        text = self._inner.provision_text(section_id, as_of)
        return self._replace(text) if section_id == self._id else text

    def __getattr__(self, name):
        return getattr(self._inner, name)
