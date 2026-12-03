"""Report lines with a 95% interval (DESIGN 6.4): the common format plus `[lo, hi]`."""
from collections.abc import Sequence

from .intervals import bootstrap, wilson


def bracket(lo: float, hi: float) -> str:
    return f"[{lo:.2f}, {hi:.2f}]"


def share(metric: str, name: str, k: int, n: int, empty: str = "no questions") -> str:
    """INFO line for k of n with a Wilson interval; SKIP when n is 0."""
    if n == 0:
        return f"SKIP {metric} {name}: {empty}"
    return f"INFO {metric} {name}: {k / n:.2f} (n={n}) {bracket(*wilson(k, n))}"


def grouped(metric: str, name: str, groups: Sequence[tuple[int, int]],
            empty: str = "no answers") -> str:
    """INFO line for a rate over items clustered in answers, with the answer bootstrap."""
    n = sum(g for _, g in groups)
    if n == 0:
        return f"SKIP {metric} {name}: {empty}"
    k = sum(h for h, _ in groups)
    return f"INFO {metric} {name}: {k / n:.2f} (n={n}) {bracket(*bootstrap(groups))}"
