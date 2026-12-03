"""The host's entrypoint for the deployed demo page (DESIGN 5.12 step 3, D12): the host loads `app`
from this file. It puts `src` first on the import path, ahead of the copy of the package the
host's build installs among the dependencies (`_vendor/`), so the package imported is the one
whose data paths match the bundle's layout (`locales/`, `data/topic_rules/`, `data/demo/`).
Local runs and tests import `jurisengine.web.deployed` directly."""
import sys
from pathlib import Path

SRC = str(Path(__file__).resolve().parent / "src")
while SRC in sys.path:
    sys.path.remove(SRC)
sys.path.insert(0, SRC)

from jurisengine.web.deployed import app  # noqa: E402  (after the path is set)

__all__ = ["app"]
