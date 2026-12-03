"""Beat 0 (DESIGN 5.9): resolve every record of an employment-event file and count outcomes,
with resolve time per record. Prints counts and timings only, never a row."""
from collections import Counter
from dataclasses import dataclass
from datetime import date
from time import perf_counter

from ..service.facts import Facts
from ..service.resolver import UNRESOLVED, resolve
from .events import Worker


@dataclass(frozen=True)
class Resolved:
    jurisdiction: str | None
    micros: float
    clarify: tuple[str, ...] = ()  # the facts an unresolved record would need (5.3 rule 3)


def resolve_all(workers: dict[Worker, Facts], as_of: date) -> list[Resolved]:
    results = []
    for facts in workers.values():
        began = perf_counter()
        resolution = resolve(facts, as_of)
        micros = (perf_counter() - began) * 1e6
        results.append(Resolved(resolution.jurisdiction, micros, resolution.clarify))
    return results


def unresolved_causes(results: list[Resolved]) -> list[str]:
    """One line per clarifying fact the unresolved records ask for (a record asking for two
    counts under each); records no single fact settles (two statutes apply) are counted last."""
    unresolved = [r for r in results if r.jurisdiction is None]
    asks = Counter(code for r in unresolved for code in r.clarify)
    lines = [f"    asks for {code}: {n}" for code, n in sorted(asks.items())]
    none = sum(1 for r in unresolved if not r.clarify)
    return lines + ([f"    no single fact settles it: {none}"] if none else [])


def count_outcomes(results: list[Resolved], covered: set[str]) -> dict[tuple[str, str], int]:
    """(jurisdiction, answerable | NOT_COVERED), or (JURISDICTION_UNRESOLVED, '')."""
    def key(r: Resolved) -> tuple[str, str]:
        if r.jurisdiction is None:
            return (UNRESOLVED, "")
        return (r.jurisdiction, "answerable" if r.jurisdiction in covered else "NOT_COVERED")
    return dict(Counter(key(r) for r in results))


def format_beat0(results: list[Resolved], covered: set[str], events: int, as_of: date) -> str:
    lines = [f"=== beat 0: jurisdiction resolution over {events} employment events, "
             f"{len(results)} records, as of {as_of.isoformat()}"]
    counts = count_outcomes(results, covered)
    for (code, status), n in sorted(counts.items(), key=lambda kv: (kv[0][0] == UNRESOLVED, kv[0][0])):
        lines.append(_count_line(code, status, n))
        if code == UNRESOLVED:
            lines += unresolved_causes(results)
    lines.append(_timing_line([r.micros for r in results]))
    return "\n".join(lines)


def _count_line(code: str, status: str, n: int) -> str:
    if code == UNRESOLVED:
        return f"  {UNRESOLVED}: {n}"
    label = f"{code} (federal)" if code == "CA" else code
    note = "answerable" if status == "answerable" else "NOT_COVERED: no statute text loaded"
    return f"  {label}: {n} ({note})"


def _timing_line(micros: list[float]) -> str:
    if not micros:
        return "  resolve time per record: no records"
    ordered = sorted(micros)
    p95 = ordered[min(len(ordered) - 1, int(0.95 * len(ordered)))]
    return (f"  resolve time per record: mean={sum(ordered) / len(ordered):.1f}us p95={p95:.1f}us "
            f"max={ordered[-1]:.1f}us total={sum(ordered) / 1000:.1f}ms")
