"""Beat 3 helpers (DESIGN 5.9): compare a replayed outcome with the stored one, and print a
question's per-step timing."""
from ..service.pipeline import Outcome

COMPARED = ("status", "jurisdiction", "reason_code", "citations", "text", "trace", "scope_refs",
            "clarify", "caveats")
STEPS = ("resolve", "retrieve", "validate", "total")


def compare(stored: Outcome, replayed: Outcome) -> str | None:
    """The first compared field that differs, or None; timings are never compared."""
    for name in COMPARED:
        if getattr(stored, name) != getattr(replayed, name):
            return name
    return None


def format_timing(timings: dict[str, float]) -> str:
    parts = [f"{s}={timings[s]:.2f}" if s in timings else f"{s}=-" for s in STEPS]
    return f"  timing: {' '.join(parts)} ms"
