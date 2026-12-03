"""Ports for the DESIGN 5.20 tests: the memory adapter over the four corpus files and the seed.

`bc_ports` is a test double. The British Columbia consolidation's window starts on 3 November
2026 (data/corpus/bc-esa-1996.txt, `@in_force_from`), so on the real corpus every October BC
record is refused OUTSIDE_CONSOLIDATION (DESIGN 5.8; tested in test_bc.py). To check the
section's hand-computed BC figures, `bc_ports` loads the same four files with only that header
line moved to 1 September 2026; the provision texts are unchanged."""
import pytest
from period_ports import CORPUS, SEED

from jurisengine.service.memory_ports import MemoryPorts

BC_HEADER = "@in_force_from 2026-11-03"


@pytest.fixture(scope="session")
def ports():
    return MemoryPorts.from_files(sorted(CORPUS.glob("*.txt")), SEED, "en")


@pytest.fixture(scope="session")
def bc_ports(tmp_path_factory):
    folder = tmp_path_factory.mktemp("corpus")
    for path in sorted(CORPUS.glob("*.txt")):
        text = path.read_text(encoding="utf-8")
        if path.name == "bc-esa-1996.txt":
            assert BC_HEADER in text, "the BC fixture's window changed; revisit this double"
            text = text.replace(BC_HEADER, "@in_force_from 2026-09-01")
        (folder / path.name).write_text(text, encoding="utf-8")
    return MemoryPorts.from_files(sorted(folder.glob("*.txt")), SEED, "en")
