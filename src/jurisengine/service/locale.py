"""User-facing strings live in locales/<lang>.json (DESIGN D5); code keys on IDs only."""
import json
from pathlib import Path

LOCALES = Path(__file__).resolve().parents[3] / "locales"


def load_locale(lang: str) -> dict[str, str]:
    return json.loads((LOCALES / f"{lang}.json").read_text(encoding="utf-8"))


def refusal_text(locale: dict[str, str], reason_code: str) -> str:
    return locale[f"reason.{reason_code}"]
