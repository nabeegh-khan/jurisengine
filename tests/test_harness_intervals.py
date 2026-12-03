"""Wilson score and answer-level bootstrap intervals (DESIGN 6.4, DECISIONS 13 Nov 2026)."""
import pytest

from jurisengine.harness.intervals import bootstrap, wilson, wilson_rate


def test_wilson_at_zero_errors_is_not_zero_width():
    lo, hi = wilson(0, 35)
    assert lo == 0.0
    assert hi == pytest.approx(0.0989, abs=1e-4)  # 3.84 / (35 + 3.84), DECISIONS


def test_wilson_at_all_successes():
    lo, hi = wilson(10, 10)
    assert hi == 1.0
    assert lo == pytest.approx(0.7225, abs=1e-4)


def test_wilson_known_value():
    lo, hi = wilson(5, 10)
    assert (lo, hi) == (pytest.approx(0.2366, abs=1e-4), pytest.approx(0.7634, abs=1e-4))


def test_wilson_rejects_empty_and_bad_counts():
    with pytest.raises(ValueError):
        wilson(0, 0)
    with pytest.raises(ValueError):
        wilson(3, 2)


def test_bootstrap_is_deterministic_and_brackets_the_rate():
    groups = [(1, 4), (0, 3), (2, 2), (0, 5), (1, 1)] * 4
    first, second = bootstrap(groups), bootstrap(groups)
    assert first == second
    rate = sum(k for k, _ in groups) / sum(n for _, n in groups)
    assert first[0] <= rate <= first[1]
    assert first[0] < first[1]


def test_bootstrap_seed_changes_bounds():
    groups = [(1, 4), (0, 3), (2, 2), (0, 5), (1, 1)] * 4
    assert bootstrap(groups, seed=14) != bootstrap(groups)


def test_bootstrap_at_zero_or_all_is_wilson_over_answers_not_zero_width():
    """Every resample is identical at 0 (or all) hallucinated claims, so the percentile
    interval is [0, 0]; the bound falls back to Wilson over answers, the effective n
    when claims cluster in answers (DECISIONS, 13 Nov 2026)."""
    assert bootstrap([(0, 3), (0, 2)]) == wilson(0, 2)
    assert bootstrap([(0, 3)] * 30) == wilson(0, 30)
    assert bootstrap([(3, 3), (2, 2)]) == wilson(2, 2)
    with pytest.raises(ValueError):
        bootstrap([])


def test_bootstrap_bounds_are_pinned():
    """2000 resamples, seed 13, nearest-rank 2.5th and 97.5th percentiles:
    stats[ceil(0.025 * 2000) - 1] = stats[49] and stats[ceil(0.975 * 2000) - 1] = stats[1949]."""
    groups = [(1, 4), (0, 3), (2, 2), (0, 5), (1, 1)] * 4
    assert bootstrap(groups) == (pytest.approx(0.144928, abs=1e-6),
                                 pytest.approx(0.448980, abs=1e-6))


def test_bootstrap_is_never_zero_width_when_every_answer_has_the_same_share():
    """Every resample gives 0.75: the bound is Wilson at the point rate over the answers."""
    assert bootstrap([(3, 4), (3, 4)]) == wilson_rate(0.75, 2)
    assert bootstrap([(1, 2)]) == wilson_rate(0.5, 1)
    lo, hi = bootstrap([(3, 4), (3, 4)])
    assert lo < 0.75 < hi


def test_answers_without_claims_are_dropped_before_resampling():
    assert bootstrap([(0, 0), (1, 1)]) == wilson(1, 1)
    with pytest.raises(ValueError):
        bootstrap([(0, 0), (0, 0)])


def test_wilson_rate_matches_wilson_at_whole_counts():
    assert wilson_rate(0.5, 10) == wilson(5, 10)
    with pytest.raises(ValueError):
        wilson_rate(1.5, 10)


def test_bootstrap_pins_both_nearest_rank_indices():
    """Ranks 48/49 and 1948/1949 differ here, so an off-by-one at either end fails."""
    groups = [(1, 2), (0, 7), (3, 13), (2, 3), (0, 9), (5, 8), (1, 10)] * 3
    assert bootstrap(groups) == (pytest.approx(0.138554, abs=1e-6), pytest.approx(0.34, abs=1e-9))
