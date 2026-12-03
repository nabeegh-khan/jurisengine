"""The demo page's prepared questions (DESIGN 5.27), read from data/demo/prepared.json. Each entry
carries its expected outcome, so a test runs every entry through the API before the demo does."""
import json
from pathlib import Path

PREPARED = Path(__file__).resolve().parents[3] / "data" / "demo" / "prepared.json"


def load_prepared(path: Path = PREPARED) -> list[dict]:
    return json.loads(path.read_text(encoding="utf-8"))
