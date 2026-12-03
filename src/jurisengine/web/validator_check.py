"""The validator check (DESIGN 5.31): one fixed record and question, answered by the real pipeline
and validator with the model generator reading a prepared draft from a file instead of the network.
It takes no input, so no request selects a generator (5.12); the trace names the draft's file."""
import json
from pathlib import Path, PureWindowsPath

from ..service.llm_client import PINS
from ..service.llm_phrased import KEY_VAR, make_llm_phrased

CHECK = Path(__file__).resolve().parents[3] / "data" / "demo" / "validator_check.json"
RECORDED = Path(__file__).resolve().parents[3] / "data" / "demo" / "recorded"  # prepared drafts (5.31)


def load_check(path: Path = CHECK) -> dict:
    """{record_id, question, draft}: the draft is a file name under data/demo/recorded."""
    raw = json.loads(path.read_text(encoding="utf-8"))
    if set(raw) != {"record_id", "question", "draft"} or not _plain_name(raw["draft"]):
        raise ValueError("validator_check.json holds record_id, question and a draft file name")
    return raw


def _plain_name(name) -> bool:
    """A bare file name under data/demo/recorded: no folder, drive or dot names (pass 2 on #181, N2)."""
    return (isinstance(name, str) and name not in ("", ".", "..") and Path(name).name == name
            and PureWindowsPath(name).name == name and ":" not in name)


class _NoCharge:
    """Nothing is spent: no model is called for a prepared draft."""
    def charge(self, *_):
        return None


def recorded_generator(question: str, draft: str, folder: Path = RECORDED):
    reply = json.loads((folder / draft).read_text(encoding="utf-8"))
    inner = make_llm_phrased(question, pin=PINS["flash-lite"], transport=lambda payload, headers, timeout: reply,
                             budget=_NoCharge(), env={KEY_VAR: "prepared-draft"})

    def recorded_draft(hits, jurisdiction, as_of, locale):
        result = inner(hits, jurisdiction, as_of, locale)
        result.meta["recorded_draft"] = draft  # the trace says the draft came from this file
        result.meta["model"] = None  # no model was called
        result.meta.pop("cost_usd", None)  # nothing was spent
        result.meta.pop("prompt", None)  # no prompt was sent
        return result

    return recorded_draft
