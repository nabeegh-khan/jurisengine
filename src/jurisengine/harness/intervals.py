"""95% intervals for the harness (DESIGN 6.4, DECISIONS 13 Nov 2026).

Wilson score for shares of answers or questions (Brown, Cai and DasGupta 2001); a
percentile bootstrap that resamples answers for claim-level rates, because claims in
one answer are not independent. Beats: Wald, which is [0, 0] at zero errors."""
import math
import random
from collections.abc import Sequence

Z95 = 1.959964  # two-sided 95% normal quantile
RESAMPLES = 2000
SEED = 13


def wilson(k: int, n: int, z: float = Z95) -> tuple[float, float]:
    """Wilson score interval for k successes in n trials."""
    if n <= 0 or not 0 <= k <= n:
        raise ValueError(f"wilson needs 0 <= k <= n and n > 0, got k={k}, n={n}")
    return wilson_rate(k / n, n, z)


def wilson_rate(p: float, n: int, z: float = Z95) -> tuple[float, float]:
    """Wilson score interval at rate p over n trials (p need not be a whole count over n)."""
    if n <= 0 or not 0.0 <= p <= 1.0:
        raise ValueError(f"wilson_rate needs 0 <= p <= 1 and n > 0, got p={p}, n={n}")
    denom = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / denom
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denom
    lo = 0.0 if p == 0.0 else max(0.0, centre - half)  # exact at the ends, not 0.99999...
    hi = 1.0 if p == 1.0 else min(1.0, centre + half)
    return lo, hi


def bootstrap(groups: Sequence[tuple[int, int]], resamples: int = RESAMPLES,
              seed: int = SEED) -> tuple[float, float]:
    """Percentile interval of sum(k) / sum(n) over answers resampled with replacement.
    `groups` is one (hallucinated claims, claims) pair per answer; same seed, same bounds.
    Answers with no claims are dropped first. When every resample gives the same rate the
    percentile interval has zero width; the bound is then Wilson at that rate over the
    answers, the effective n when claims cluster in answers (DECISIONS)."""
    groups = [g for g in groups if g[1] > 0]
    if not groups:
        raise ValueError("bootstrap needs at least one answer with a claim")
    rng = random.Random(seed)
    stats = sorted(_rate([rng.choice(groups) for _ in groups]) for _ in range(resamples))
    lo, hi = percentiles(stats)
    if lo == hi:
        return wilson_rate(_rate(groups), len(groups))
    return lo, hi


def percentiles(stats: Sequence[float]) -> tuple[float, float]:
    """Nearest-rank 2.5th and 97.5th percentiles of sorted values: indices
    ceil(0.025 R) - 1 and ceil(0.975 R) - 1 (49 and 1949 for R = 2000)."""
    r = len(stats)
    return stats[math.ceil(0.025 * r) - 1], stats[math.ceil(0.975 * r) - 1]


def bootstrap_stat(items: Sequence, stat, n: int, resamples: int = RESAMPLES,
                   seed: int = SEED) -> tuple[float, float] | None:
    """Percentile interval of stat(sample) over items resampled with replacement; samples
    where stat is None are left out. Zero width falls back to Wilson at stat(items) over n."""
    point = stat(items)
    if point is None or not items:
        return None
    rng = random.Random(seed)
    values = [stat([rng.choice(items) for _ in items]) for _ in range(resamples)]
    values = sorted(v for v in values if v is not None)
    lo, hi = percentiles(values) if values else (point, point)
    return wilson_rate(point, n) if lo == hi else (lo, hi)


def _rate(sample: Sequence[tuple[int, int]]) -> float:
    total = sum(n for _, n in sample)
    return sum(k for k, _ in sample) / total if total else 0.0
