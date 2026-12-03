"""The --error-log report (DESIGN 6.5): detection over every kept row, open and fixed (INFO);
non-recurrence over fixed rows, the one gated line (threshold 1.00, exit 1 on FAIL); the count
of open rows; INFO slices by cause and by outcome. Both numbers print SKIP at n=0 and are never
summed with each other or with 6.1's lines. Requests replay on the memory adapter over the
--fixtures and --seed given, with the extractive generator."""
from __future__ import annotations

import sys
from contextlib import ExitStack
from pathlib import Path

from ..service.cli import open_ports
from .error_log import InputError, is_right, load_rows, replay
from .infolines import bracket, share
from .intervals import wilson

DETECTION = "error_log_detection"
NONRECURRENCE = "error_log_nonrecurrence"
THRESHOLD = 1.0
SLICE_KEYS = ("cause", "outcome")


def run_error_log(log: Path, fixtures: Path, seed: Path) -> int:
    """Print the report; 0 when non-recurrence passes or is SKIP, 1 on FAIL, 2 on an input error."""
    print("INFO adapter memory")
    try:
        rows = load_rows(log)
    except (InputError, OSError, UnicodeDecodeError) as err:  # an input error (6.1, 6.5)
        print(f"error: {err}", file=sys.stderr)
        return 2
    detected = {r["id"]: not is_right(r, r["wrong"]) for r in rows}
    with ExitStack() as stack:
        try:  # only opening the ports: an error inside a replay is not an input error
            ports = stack.enter_context(open_ports("memory", fixtures, seed, "en"))
        except OSError as err:  # absent or empty --fixtures, unreadable --seed
            print(f"error: {err}", file=sys.stderr)
            return 2
        held = {r["id"]: is_right(r, replay(r, ports)) for r in rows if r["fix_commit"]}
    lines, ok = report_lines(rows, detected, held)
    print("\n".join(lines))
    return 0 if ok else 1


def report_lines(rows: list[dict], detected: dict[str, bool],
                 held: dict[str, bool]) -> tuple[list[str], bool]:
    """The overall lines, then one detection and one non-recurrence INFO line per slice.
    `held[id]` is True when a fixed row's replayed request scores right today."""
    lines = [_share(DETECTION, "overall", detected, "no rows"),
             _gated("overall", held),
             f"INFO error_log_open overall: {len(rows) - len(held)}"]
    for key in SLICE_KEYS:
        for value in sorted({r[key] for r in rows}):
            ids = {r["id"] for r in rows if r[key] == value}
            name = f"{key}={value}"
            lines.append(_share(DETECTION, name, _subset(detected, ids), "no rows"))
            lines.append(_share(NONRECURRENCE, name, _subset(held, ids), "no fixed rows"))
    return lines, all(held.values())


def _subset(flags: dict[str, bool], ids: set[str]) -> dict[str, bool]:
    return {i: v for i, v in flags.items() if i in ids}


def _share(metric: str, name: str, flags: dict[str, bool], empty: str) -> str:
    return share(metric, name, sum(flags.values()), len(flags), empty)


def _gated(name: str, held: dict[str, bool]) -> str:
    """The gated overall line. A new writer, not report._line, which never prints SKIP for a
    hard gate's overall line at n=0 (6.5)."""
    n = len(held)
    if n == 0:
        return f"SKIP {NONRECURRENCE} {name}: no fixed rows"
    k = sum(held.values())
    status = "PASS" if k / n >= THRESHOLD else "FAIL"
    return (f"{status} {NONRECURRENCE} {name}: {k / n:.2f} (threshold {THRESHOLD:.2f}, n={n}) "
            f"{bracket(*wilson(k, n))}")
