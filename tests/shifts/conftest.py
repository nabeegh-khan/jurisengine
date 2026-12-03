"""Ports for the DESIGN 5.21 tests: the memory adapter over the four corpus files and the seed.

`bc_ports` is the BC test copy of DESIGN 5.20 (tests/period/conftest.py): the BC consolidation's
window starts on 3 November 2026, so an October BC range is outside it; the copy moves only that
header line to 1 September 2026 and leaves every provision text unchanged."""
import pytest
from shift_helpers import CORPUS, SEED

from jurisengine.service.memory_ports import MemoryPorts

BC_HEADER = "@in_force_from 2026-11-03"


@pytest.fixture(scope="session")
def ports():
    return MemoryPorts.from_files(sorted(CORPUS.glob("*.txt")), SEED, "en")


@pytest.fixture(scope="session")
def bc_ports(tmp_path_factory):
    folder = tmp_path_factory.mktemp("shift_corpus")
    for path in sorted(CORPUS.glob("*.txt")):
        text = path.read_text(encoding="utf-8")
        if path.name == "bc-esa-1996.txt":
            assert BC_HEADER in text, "the BC fixture's window changed; revisit this double"
            text = text.replace(BC_HEADER, "@in_force_from 2026-09-01")
        (folder / path.name).write_text(text, encoding="utf-8")
    return MemoryPorts.from_files(sorted(folder.glob("*.txt")), SEED, "en")
